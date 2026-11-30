"""Inspect archive assets and write native or LovePet-specific replacements."""

from contextlib import contextmanager
import json
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

from role_builder import CONTROL_DIR, JSON_LIMIT, clean_reference
from role_layers import MAX_OVERRIDE_BYTES, MAX_OVERRIDE_TOTAL, OVERRIDE_DIRECTORY, validate_layer_image
from viewer_formats import (CONFIG_DIR, META, WorkshopContents, asset_ending, decode_chunk, extract_member,
                            make_mask, members, open_role_archive, read_viewer_meta, verify_workshop_controls,
                            role_manifest, wardrobe_paths, workshop_index, write_workshop_archive)


def detected_extension(data):
    for kind in ("texture", "sound", ".moc3", ".moc", ".json"):
        try:
            return asset_ending(data[:1024], kind)
        except ValueError:
            pass
    if data.lstrip().startswith((b"#Live2D", b"$fps", b"$fadein", b"PARAM_")) or b"$fps=" in data[:1024]:
        return ".mtn"
    return ""


def checked_replacement(original, path):
    path = Path(path)
    if not 0 < path.stat().st_size <= MAX_OVERRIDE_BYTES:
        raise ValueError("单个替换素材需小于 64 MiB")
    data = path.read_bytes()
    extension = detected_extension(data)
    textures = {".png", ".jpg", ".webp"}
    sounds = {".wav", ".mp3", ".ogg", ".m4a", ".flac"}
    same_type = extension == original or any({extension, original} <= category for category in (textures, sounds))
    if not original or not same_type:
        raise ValueError("替换文件须与原素材同类，例如贴图换贴图、动作配置换 JSON。")
    if extension in textures:
        validate_layer_image(data, extension[1:])
    if extension == ".json":
        if len(data) > JSON_LIMIT or not isinstance(json.loads(data.decode("utf-8-sig")), dict):
            raise ValueError("JSON 素材必须是 12 MiB 以内的对象")
    return extension, data


@contextmanager
def inspect_assets(source):
    source = Path(source)
    workshop = {}
    with open_role_archive(source, workshop) as (archive, suffix):
        files = members(archive)
        wrapped = isinstance(archive, WorkshopContents)
        inner = archive.inner if wrapped else archive
        inner_files = members(inner) if wrapped else files
        mask = lambda _name: b""
        if suffix == ".lpk":
            meta = read_viewer_meta(inner, inner_files)
            first = next(iter(wardrobe_paths(meta, inner_files)))
            try:
                mask = make_mask(source, inner, meta, workshop, first)
            except ValueError:
                if workshop:
                    raise
                # A separated encrypted LPK can still be inventoried or extracted in raw form.
        catalog = verify_workshop_controls(archive, role_manifest(archive)) if wrapped and role_manifest(archive).get("version") == 4 else {}
        replacements = catalog.get("overrides", {})
        replacement_data = {name: archive.read(CONTROL_DIR + name) for name in replacements.values()}
        entries = {}
        for name, info in files.items():
            original = name not in getattr(archive, "control", {}) and name not in {META, "config.mlve"}
            entries[("内包", name)] = (archive, info, mask(name) if original else b"", original and bool(workshop))
        if workshop:
            with ZipFile(source) as outer:
                for name, info in members(outer).items():
                    if not name.endswith(".lpk") and not any(fragment in name.split("/") for fragment in ("LovePetConfig", "LovePetControl")):
                        entries[("工坊外层", name)] = (outer, info, b"", False)
                yield entries, replacements, replacement_data
        else:
            yield entries, replacements, replacement_data


def read_asset(entry, limit=MAX_OVERRIDE_BYTES):
    archive, member, mask, _ = entry
    with archive.open(member) as stream:
        return decode_chunk(stream.read(limit), mask)


def extract_asset(entry, target):
    archive, member, mask, _ = entry
    with archive.open(member) as stream, Path(target).open("wb") as output:
        while chunk := stream.read(1024 * 1024):
            output.write(decode_chunk(chunk, mask))


def include_override(mapping, data, member, extension, contents):
    old = mapping.get(member)
    length = sum(len(value) for name, value in data.items() if name != old)
    if (len(mapping) >= 32 and not old) or length + len(contents) > MAX_OVERRIDE_TOTAL:
        raise ValueError("最多可替换 32 个素材，合计不超过 256 MiB")
    if old:
        data.pop(old)
    name = OVERRIDE_DIRECTORY + uuid4().hex + extension
    mapping[member] = name
    data[name] = contents


def replace_workshop_assets(source, output, changes):
    source, output = Path(source), Path(output)
    if output.suffix.lower() != ".wpk":
        raise ValueError("原生工坊包请选择 WPK 输出")
    if not changes:
        raise ValueError("请先在素材工作台添加工坊底包替换")
    with TemporaryDirectory() as folder:
        folder = Path(folder)
        with ZipFile(source) as outer:
            files = members(outer)
            index, config = workshop_index(outer, files)
            prefix = index.removesuffix("config.json")
            raw_lpk = clean_reference(config["lpkFile"])
            nested = prefix + raw_lpk if prefix + raw_lpk in files else raw_lpk
            cover = prefix + clean_reference(config["previewFile"]) if config.get("previewFile") else None
            order = [name for name in (cover, nested, index) if name in files]
            inner_path = folder / "incoming.lpk"
            extract_member(outer, nested, inner_path)
            patched = folder / "edited.lpk"
            with ZipFile(inner_path) as inner, ZipFile(patched, "w", compression=ZIP_DEFLATED) as archive:
                original = members(inner)
                meta = read_viewer_meta(inner, original)
                paths = wardrobe_paths(meta, original)
                masks = make_mask(source, inner, meta, config, next(iter(paths)))
                if set(changes) - (set(original) - {META, "config.mlve"}):
                    raise ValueError("原生修改引用了不存在或不可替换的 LPK 资源")
                for name in original:
                    if name in changes:
                        archive.writestr(name, decode_chunk(changes[name], masks(name)))
                    else:
                        with inner.open(original[name]) as old, archive.open(name, "w") as new:
                            while chunk := old.read(1024 * 1024):
                                new.write(chunk)
            output_files = {nested: patched}
            for name in dict.fromkeys((*order, *files)):
                if name == nested or name.startswith((prefix + CONFIG_DIR, prefix + CONTROL_DIR)):
                    continue
                file = folder / "outer" / PurePosixPath(name)
                extract_member(outer, name, file)
                output_files[name] = file
        ordered = {name: output_files[name] for name in dict.fromkeys((*order, *output_files))}
        write_workshop_archive(output, ordered, order, prefix, config)
    return output
