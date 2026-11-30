"""Native ViewerEX model documents and export operations for the Electron workbench."""

from contextlib import contextmanager
import json
from pathlib import Path, PurePosixPath
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

from role_builder import JSON_LIMIT, clean_reference, from_folder, json_bytes, read_json, safe
from viewer_formats import (MODEL_LIMIT, WORKSHOP_MODEL_LINK, convert_package,
                            create_authored_package, create_workshop_base, create_workshop_project,
                            decode_chunk, inspect_source, load_layer_project, make_mask, members,
                            open_role_archive, read_viewer_meta, wardrobe_paths, write_native_lpk, write_workshop)
from workshop_assets import replace_workshop_assets


def is_source_model(source):
    return source.suffix.lower() == ".json" and source.is_file()


@contextmanager
def native_models(source):
    workshop = {}
    with open_role_archive(source, workshop, native_only=True) as (inner, _):
        files = members(inner, native_only=True)
        meta = read_viewer_meta(inner, files)
        roots = wardrobe_paths(meta, files)
        if len(roots) > MODEL_LIMIT:
            raise ValueError("工坊模型入口过多")
        mask_for = make_mask(source, inner, meta, workshop, next(iter(roots)))

        def load(name):
            if name not in files or files[name].file_size > JSON_LIMIT:
                raise ValueError(f"模型配置缺失或过大 {name}")
            return json.loads(decode_chunk(inner.read(files[name]), mask_for(name)).decode("utf-8-sig"))

        yield roots, files, load


def list_models(source):
    if source.is_dir():
        return {"models": [], "kind": "folder"}
    if is_source_model(source):
        return {"models": [{"path": source.name, "label": source.stem}], "kind": "source"}
    with native_models(source) as (roots, files, load):
        pending = dict(roots)
        models = {}
        while pending:
            name = next(iter(pending))
            label = pending.pop(name)
            if name in models:
                continue
            if len(models) >= MODEL_LIMIT:
                raise ValueError("工坊子模型过多")
            data = load(name)
            config = data.get("Options", data.get("options")) or {}
            models[name] = label or config.get("Id", config.get("id")) or name
            motions = data.get("FileReferences", data).get("Motions", data.get("motions", {})) or {}
            for rows in motions.values():
                for row in rows if isinstance(rows, list) else ():
                    if not isinstance(row, dict):
                        continue
                    for field in ("Command", "command", "PostCommand", "post_command"):
                        command = row.get(field)
                        if not isinstance(command, str):
                            continue
                        for match in WORKSHOP_MODEL_LINK.finditer(command):
                            target = match[1].replace(r"\ ", " ")
                            relative = str(PurePosixPath(name).parent / target)
                            target = target if target in files else relative
                            if target in files and target not in models:
                                pending.setdefault(target, "")
    return {"models": [{"path": name, "label": str(label)} for name, label in models.items()],
            "kind": source.suffix.lower().lstrip(".")}


def read_model(source, member):
    member = safe(member)
    if is_source_model(source):
        if member != source.name or source.stat().st_size > JSON_LIMIT:
            raise ValueError("源模型配置缺失或过大")
        return read_json(source)
    with native_models(source) as (_, __, load):
        return load(member)


def spine_slot_ids(model, load):
    if not isinstance(model, dict) or model.get("type") != 9 or not isinstance(model.get("skeleton"), str):
        return []
    try:
        skeleton = load(clean_reference(model["skeleton"]))
    except (OSError, ValueError, BadZipFile):
        return []
    slots = skeleton.get("slots") if isinstance(skeleton, dict) else None
    if not isinstance(slots, list):
        return []
    return list(dict.fromkeys(slot["name"] for slot in slots
                              if isinstance(slot, dict) and isinstance(slot.get("name"), str) and slot["name"]))


def model_document(source, member):
    member = safe(member)
    if is_source_model(source):
        config = read_model(source, member)
        directory = source.parent.resolve()

        def load_skeleton(name):
            path = (directory / name).resolve()
            if not path.is_relative_to(directory) or path.stat().st_size > JSON_LIMIT:
                return None
            return read_json(path)

        return {"config": config, "slotIds": spine_slot_ids(config, load_skeleton)}

    with native_models(source) as (_, files, load):
        config = load(member)

        def load_skeleton(name):
            relative = str(PurePosixPath(member).parent / name)
            return load(relative if relative in files else name)

        return {"config": config, "slotIds": spine_slot_ids(config, load_skeleton)}


def inspect_document(source):
    if source.is_dir():
        if not (source / "role.json").is_file():
            raise ValueError("素材文件夹缺少 role.json")
        catalog, files = from_folder(source)
        return {"format": "素材文件夹", "name": catalog["name"], "costumes": len(catalog["costumes"]),
                "voices": len(catalog["voices"]), "files": len(files)}
    if is_source_model(source):
        model = read_model(source, source.name)
        if not isinstance(model, dict):
            raise ValueError("模型配置需要 JSON 对象")
        refs = model.get("FileReferences", model)
        modern = isinstance(model.get("FileReferences"), dict)
        if not isinstance(refs, dict):
            raise ValueError("模型资源索引无效")
        groups = refs.get("Motions" if modern else "motions")
        areas = model.get("HitAreas" if modern else "hit_areas")
        kind = "Spine" if model.get("type") == 9 else "Cubism 3+" if modern else "Cubism 2"
        if not (model.get("type") == 9 or modern or any(key in model for key in ("model", "motions", "hit_areas"))):
            raise ValueError("无法识别此模型配置 JSON")
        return {"format": kind, "name": source.name,
                "motionGroups": len(groups) if isinstance(groups, dict) else 0,
                "hitAreas": len(areas) if isinstance(areas, list) else 0}
    return inspect_source(source)


def edited_models(source, edits):
    if not isinstance(edits, dict) or len(edits) > MODEL_LIMIT:
        raise ValueError("无法识别工坊编辑数据")
    if not edits:
        return {}
    available = {item["path"] for item in list_models(source)["models"]}
    if edits.keys() - available:
        raise ValueError("编辑数据引用了不存在的模型")
    result = {}
    for member, model in edits.items():
        if not isinstance(model, dict):
            raise ValueError("工坊模型配置需要 JSON 对象")
        refs = model.get("FileReferences", model)
        motions = refs.get("Motions", refs.get("motions", {}))
        if not isinstance(motions, dict) or any(not isinstance(rows, list) for rows in motions.values()):
            raise ValueError("动作组格式无效")
        areas = model.get("HitAreas", model.get("hit_areas", []))
        if not isinstance(areas, list) or len(areas) > 128:
            raise ValueError("触控区域最多支持 128 项")
        data = json_bytes(model)
        if len(data) > JSON_LIMIT:
            raise ValueError("模型配置过大")
        result[member] = data
    return result


def export(request):
    source = Path(request["source"])
    output = Path(request["output"])
    preview = Path(request["preview"]) if request.get("preview") else None
    mode = request["mode"]
    edits = request.get("edits", {})
    suffix = output.suffix.lower()
    if suffix not in {".lpk", ".wpk"}:
        raise ValueError("请选择 LPK 或 WPK 输出")
    if mode == "extension":
        if source.suffix.lower() != ".wpk" or suffix != ".wpk" or edits:
            raise ValueError("LuvPetConfig 从已导出的工坊 WPK 生成 WPK 副本")
        if source.resolve() == output.resolve():
            raise ValueError("请为 LuvPetConfig 副本选择另一个输出文件")
        controls = Path(request["controls"]) if request.get("controls") else None
        layers = load_layer_project(request["layers"]) if request.get("layers") else None
        convert_package(source, output, controls=controls, layers=layers)
        return {"path": str(output.resolve())}
    changes = edited_models(source, edits)
    if is_source_model(source):
        create_workshop_project(source, output, preview, model_data=edits.get(source.name),
                                exstudio_recipe=request.get("exstudioRecipe"), native_workshop=request.get("nativeWorkshop", False),
                                workshop_details=request.get("workshopDetails"))
    elif source.is_dir():
        create_authored_package(source, output, preview)
    elif suffix == ".lpk":
        write_native_lpk(source, output, changes)
    elif source.suffix.lower() == ".lpk":
        if changes:
            with TemporaryDirectory() as directory:
                staged = Path(directory) / "native.wpk"
                create_workshop_base(source, staged, preview)
                replace_workshop_assets(staged, output, changes)
        else:
            create_workshop_base(source, output, preview)
    elif changes:
        replace_workshop_assets(source, output, changes)
    else:
        with native_models(source) as (roots, _, load):
            load(next(iter(roots)))
        write_workshop(source, output)
    return {"path": str(output.resolve())}


def run(request):
    operation = request["operation"]
    source = Path(request["source"])
    if operation == "open":
        return list_models(source)
    if operation == "model":
        return model_document(source, request["member"])
    if operation == "inspect":
        return inspect_document(source)
    if operation == "export" and request.get("mode") in {"base", "extension"}:
        return export(request)
    raise ValueError("无法识别的制作操作")


def main():
    if sys.argv[1:2] == ["--mcp"]:
        from workshop_mcp import main as run_mcp

        run_mcp(sys.argv[2:])
        return
    try:
        request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        result = {"ok": True, "data": run(request)}
    except (OSError, ValueError, TypeError, AttributeError, KeyError, BadZipFile) as error:
        result = {"ok": False, "error": str(error)}
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))


if __name__ == "__main__":
    main()
