"""EX Studio Workshop export from Cubism projects and controlled metadata."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
from struct import pack, unpack
from tempfile import TemporaryDirectory
from time import time_ns
from uuid import NAMESPACE_URL, uuid4, uuid5
from zipfile import ZIP_STORED, ZipFile, ZipInfo

ORDER = {
    'root': 'Version ConfVer Type Bounds FileReferences Controllers HitAreas Options',
    'refs': 'Moc Textures Physics PhysicsV2 Pose Motions UserData DisplayInfo Expressions',
    'options': 'Id Name ScaleFactor X Y AnisoLevel TexFixed TexType',
    'motion': 'Name Language File Sound WrapMode Text Choices TextDuration TextDelay FadeIn FadeInLoop FadeOut Command PostCommand MotionDuration Priority Interruptable NextMtn VarFloats',
    'paramHitItem': 'Name Id HitArea Type Axis MinValue MaxValue Factor ReleaseTime ReleaseType LockParam LowPriority',
    'eyes': 'Id Min Max BlendMode Input',
}


CONTROLLER_ORDER = (
    "ParamHit", "ParamLoop", "KeyTrigger", "ParamTrigger", "AreaTrigger", "HandTrigger", "EyeBlink",
    "LipSync", "MouseTracking", "AutoBreath", "ExtraMotion", "Accelerometer", "Microphone", "Transform",
    "FaceTracking", "HandTracking", "ParamValue", "PartOpacity", "ArtmeshOpacity", "ArtmeshColor",
    "ArtmeshCulling", "IntimacySystem", "Battery",
)
COMMAND_RESOURCE = {"add_submodel": 1, "remove_submodel": 1, "replace_tex": 2}
COMMAND_TOKEN = re.compile(r"(?:\\ |[^\s;])+")


def legacy_field(name):
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def controller_defaults():
    return {
        "MouseTracking": {"SmoothTime": 0.15, "Enabled": True},
        "AutoBreath": {"Enabled": True}, "ExtraMotion": {"Enabled": True},
        "Accelerometer": {"Enabled": True}, "FaceTracking": {"Enabled": True},
        "ArtmeshCulling": {"DefaultMode": 0},
    }


def compact(value):
    return json.dumps(value, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


def ordered(value, order):
    keys = dict.fromkeys((*order.split(), *value))
    return {key: value[key] for key in keys if key in value}


def native_drag_item(source):
    item = dict(source)
    for key, default in (("Type", 0), ("Enabled", True), ("Weight", 1)):
        if item.get(key) == default:
            del item[key]
    for key in ("MinValue", "MaxValue"):
        if key in item:
            item[key] = float(item[key])
    if "Factor" in item:
        # EX Studio's round-trip Single format tries seven significant digits first.
        encoded = pack("<f", item["Factor"])
        value, = unpack("<f", encoded)
        short = float(format(value, ".7g"))
        item["Factor"] = short if pack("<f", short) == encoded else float(format(value, ".9g"))
    return ordered(item, ORDER["paramHitItem"])


def rewrite_references(model, names):
    def rewrite_command(value):
        commands = value.split(";")
        result = []
        compact_model_commands = False
        for command in commands:
            parts = list(COMMAND_TOKEN.finditer(command))
            if parts:
                verb = parts[0][0].casefold()
                index = COMMAND_RESOURCE.get(verb)
                if index is not None and index < len(parts):
                    path = parts[index]
                    original = path[0].replace("\\ ", " ").replace("\\", "/")
                    if original in names:
                        command = command[:path.start()] + names[original] + command[path.end():]
                        compact_model_commands |= verb in ("add_submodel", "remove_submodel")
            result.append(command)
        return ";".join(item.strip() for item in result) if compact_model_commands else ";".join(result)

    if isinstance(model, dict):
        return {key: rewrite_command(value) if key.lower() in ("command", "postcommand", "post_command")
                and isinstance(value, str) else rewrite_references(value, names)
                for key, value in model.items()}
    if isinstance(model, list):
        return [rewrite_references(value, names) for value in model]
    if isinstance(model, str):
        return names.get(model.replace("\\", "/"), model)
    return model


def canonical_legacy(source, names):
    shaped = deepcopy(source)
    defaults = controller_defaults()
    defaults.update({"EyeBlink": {"MinInterval": 500, "MaxInterval": 6000, "Enabled": True}, "LipSync": {"Gain": 5.0}})
    configured = shaped.get("controllers", {})
    shaped["controllers"] = {
        legacy_field(key): configured.get(
            legacy_field(key), {legacy_field(name): value for name, value in defaults.get(key, {}).items()}
        )
        for key in CONTROLLER_ORDER
    }
    shaped.setdefault("type", 0)
    shaped.setdefault("conf_ver", 0)
    shaped.setdefault("physics_v2", {})
    if "options" in shaped:
        shape = " ".join(legacy_field(name) for name in ORDER["options"].split())
        shaped["options"] = ordered(shaped["options"], shape)
    if "hit_areas" in shaped:
        shaped["hit_areas"] = [
            ordered(area, "name id order motion press_motion release_motion enter_motion exit_motion ignore_visibility enabled")
            for area in shaped["hit_areas"]
        ]
    motion_order = " ".join(legacy_field(name) for name in ORDER["motion"].split())
    for rows in shaped.get("motions", {}).values():
        rows[:] = [ordered({key: value for key, value in row.items()
                            if value or key not in ("interruptable", "command", "post_command", "var_floats")},
                           motion_order)
                   for row in rows]
    shaped = rewrite_references(shaped, names)
    return ordered(shaped, "version conf_ver type bounds model textures physics pose expressions controllers hit_areas motions physics_v2 options")


def canonical_model(model, paths):
    if "FileReferences" not in model:
        return canonical_legacy(model, paths)
    shaped = workshop_model(model, paths)
    refs = shaped['FileReferences']
    for rows in refs.get('Motions', {}).values():
        rows[:] = [ordered(row, ORDER['motion']) for row in rows]
    shaped['FileReferences'] = ordered(refs, ORDER['refs'])
    if "Options" in shaped:
        shaped["Options"] = ordered(shaped["Options"], ORDER["options"])
    controllers = shaped['Controllers']
    if 'Items' in controllers['ParamHit']:
        controllers['ParamHit']['Items'] = [native_drag_item(item) for item in controllers['ParamHit']['Items']]
        controllers['ParamHit'] = ordered(controllers['ParamHit'], 'Items Enabled')
    if 'Items' in controllers['EyeBlink']:
        controllers['EyeBlink']['Items'] = [
            ordered(item, ORDER['eyes']) for item in controllers['EyeBlink']['Items']
        ]
    return ordered(shaped, ORDER['root'])


class NativeZipInfo(ZipInfo):
    def _encodeFilenameFlags(self):
        return self.filename.encode('utf-8'), self.flag_bits | 0x800


def stored_entry(archive, name, payload, timestamp):
    date = datetime.fromisoformat(timestamp) if isinstance(timestamp, str) else timestamp
    item = NativeZipInfo(name, date.timetuple()[:6])
    item.create_system = 0
    item.create_version = 51
    item.extract_version = 10
    item.compress_type = ZIP_STORED
    archive.writestr(item, payload)
    # Python adds its default permissions to unset attributes. EX Studio emits zero.
    item.external_attr = 0


def member_id(name):
    return hashlib.md5(name.encode('utf-8'), usedforsecurity=False).hexdigest()


def workshop_model(source, names):
    model = deepcopy(source)
    groups = model.pop("Groups", [])
    name = model.pop("Name", None)
    if not model.get("Options") and name:
        model["Options"] = {"Name": name, "TexFixed": True, "TexType": 0}
    model.setdefault("ConfVer", 0)
    model.setdefault("Type", 0)
    refs = model["FileReferences"]
    if refs.get("Physics") and not refs.get("PhysicsV2"):
        refs["PhysicsV2"] = {"File": refs["Physics"]}
    elif refs.get("PhysicsV2", {}).get("File"):
        refs.setdefault("Physics", refs["PhysicsV2"]["File"])
    for key in ("Pose", "Expressions", "DisplayInfo"):
        if not refs.get(key):
            refs.pop(key, None)

    configured = model.get("Controllers", {})
    defaults = controller_defaults()
    controllers = {key: configured.get(key, defaults.get(key, {})) for key in CONTROLLER_ORDER}
    model["Controllers"] = controllers
    for settings in controllers.values():
        if settings.get("Items") == []:
            del settings["Items"]
    if model.get("HitAreas") == []:
        del model["HitAreas"]

    for group in groups:
        key = group.get("Name")
        if group.get("Target") != "Parameter" or key not in ("EyeBlink", "LipSync") or controllers[key]:
            continue
        items = [{"Id": name, "Min": 0.0, "Max": 1.0, "Input": 0} for name in group.get("Ids", [])]
        if key == "EyeBlink":
            for item in items:
                item["BlendMode"] = 2
            controllers[key] = {"MinInterval": 500, "MaxInterval": 6000, "Items": items, "Enabled": True}
        else:
            controllers[key] = {"Gain": 5.0, "Items": items, "Enabled": True}
    for row in controllers["ParamHit"].get("Items", []):
        row.setdefault("ReleaseType", 0)
    for rows in refs.get("Motions", {}).values():
        for row in rows:
            if row.pop("FileLoop", False) and not row.get("WrapMode"):
                row["WrapMode"] = 1
            for key in ("WrapMode", "Interruptable", "Command", "PostCommand", "VarFloats"):
                if key in row and not row[key]:
                    del row[key]

    return rewrite_references(model, names)


@dataclass(frozen=True)
class ProjectMember:
    relative: str
    name: str
    texture: bool = False
    model_json: bytes | None = None


class ModelGraph:
    def __init__(self, origin, files, root_name, root_model):
        self.origin = origin
        self.files = files
        self.documents = {root_name: root_model}
        self.members = {}
        self.visited = set()
        self.editor_only = set()

    def resolve(self, model, value):
        from viewer_formats import clean_reference

        relative = clean_reference(value)
        local = (PurePosixPath(model).parent / relative).as_posix()
        if local in self.files:
            return local
        if relative in self.files:
            return relative
        raise ValueError(f"EX Studio 对照导出找不到资源 {value}")

    def document(self, relative):
        if relative not in self.documents:
            from viewer_formats import read_json

            self.documents[relative] = read_json(self.files[relative])
        return self.documents[relative]

    def model_member(self, relative):
        model = self.document(relative)
        suffix = ".bin3" if "FileReferences" in model else ".bin"
        return member_id((self.origin / relative).as_posix()) + suffix

    def visit(self, relative):
        if relative in self.visited:
            return
        self.visited.add(relative)
        model = self.document(relative)
        modern = "FileReferences" in model
        suffix = ".bin3" if modern else ".bin"
        refs = model["FileReferences"] if modern else model
        key = (lambda name: name) if modern else legacy_field
        groups = refs.get(key("Motions"), {})
        rows = [row for group in groups.values() for row in group]
        commands = []
        for row in rows:
            row_commands = []
            for field in (key("Command"), key("PostCommand")):
                for command in row.get(field, "").split(";"):
                    parts = COMMAND_TOKEN.findall(command)
                    if parts:
                        verb = parts[0].casefold()
                        index = COMMAND_RESOURCE.get(verb)
                        if index is not None and index < len(parts):
                            row_commands.append((verb, parts[index]))
            commands.append((row, row_commands))

        names = {}
        children = set()
        for _, row_commands in commands:
            for verb, value in row_commands:
                path = value.replace("\\ ", " ").replace("\\", "/")
                if verb in ("add_submodel", "remove_submodel") and path.endswith((".model.json", ".model3.json")):
                    child = self.resolve(relative, path)
                    names[path] = self.model_member(child)
                    if verb == "add_submodel":
                        children.add(child)

        # The model exporter materializes the linked actors in path order
        # before writing the carrier, including shared assets only once.
        for child in sorted(children):
            self.visit(child)

        def asset(value, *, texture=False):
            if not value:
                return
            normalized = value.replace("\\ ", " ").replace("\\", "/")
            path = self.resolve(relative, normalized)
            name = member_id(str(self.origin / path)) + suffix
            self.members.setdefault(name, ProjectMember(path, name, texture))
            names[normalized] = name

        asset(refs.get("Moc" if modern else "model"))
        for value in refs.get(key("Textures"), []):
            asset(value, texture=True)
        for row in refs.get(key("Expressions"), []):
            asset(row.get(key("File")))
        physics_file = refs.get(key("Physics")) or (refs.get(key("PhysicsV2") if modern else "physics_v2") or {}).get(key("File"))
        asset(physics_file)
        asset(refs.get(key("Pose")))
        for row, row_commands in commands:
            asset(row.get(key("Sound")))
            asset(row.get(key("File")))
            for verb, value in row_commands:
                if verb == "replace_tex":
                    asset(value, texture=True)
        asset(refs.get("UserData" if modern else "userdata"))
        if refs.get("DisplayInfo"):
            self.editor_only.add(self.resolve(relative, refs["DisplayInfo"]))
        name = self.model_member(relative)
        self.members[name] = ProjectMember(relative, name, model_json=compact(canonical_model(model, names)))


def workshop_recipe(model_file, model, title, *, author="", description="", preview_first=True):
    now = time_ns() // 1_000_000
    stamp = datetime.fromtimestamp(now / 1000)
    identity = model.get("Options", {}).get("Id") or f"{model_file.as_posix()}:{title}"
    item_id = uuid5(NAMESPACE_URL, "https://luvpet/workshop/" + identity).int & ((1 << 64) - 1)
    return {
        "itemId": str(item_id), "modelId": str(now), "key": str(uuid4()),
        "title": title, "author": author, "description": description,
        "previewFile": stamp.strftime("%Y%m%d%H%M%S") + ".png",
        "previewFirst": preview_first,
        "previewTime": stamp.isoformat(), "exportTime": stamp.isoformat(),
        "originalProjectDirectory": model_file.parent.as_posix(),
        "textureTimes": [stamp.isoformat()] * len(model["FileReferences"].get("Textures", [])),
    }


def workshop_metadata(recipe, title):
    from viewer_formats import clean_reference

    item = recipe["itemId"]
    key = recipe["key"]
    preview = clean_reference(recipe["previewFile"])
    author = recipe.get("author", "")
    description = recipe.get("description", "")
    if not (isinstance(item, str) and re.fullmatch(r"[0-9]{1,20}", item)
            and isinstance(key, str) and re.fullmatch(r"[0-9a-fA-F-]{36}", key)
            and isinstance(author, str) and isinstance(description, str)
            and len(author) <= 200 and len(description) <= 8000
            and "/" not in preview and preview.lower().endswith(".png")):
        raise ValueError("EX Studio 对照配置中的工坊编号、封面或介绍不正确")
    return {
        "lpkFile": item + ".lpk", "file": "", "previewFile": preview, "fileId": item, "type": 0,
        "stereoMode": 0, "title": title, "author": author, "description": description, "metaData": key,
    }


def export_native_project(model_file, output, cover_file, model, files, recipe, title=None):
    """Rebuild an EX Studio export from metadata and the authoring project."""
    from role_layers import read_layer_image
    from viewer_formats import META, clean_reference, decode_chunk, member_mask, valid_label
    from workshop_texture import padded_texture

    refs = model.get("FileReferences", {})
    if model.get("Version") != 3 or model.get("Type", 0) not in (0, 3) or "Moc" not in refs:
        raise ValueError("EX Studio 字节对照需要 Cubism 3 或更新版本的主模型")
    workshop = output.suffix.lower() == ".wpk"
    required = {"modelId", "title", "exportTime", "originalProjectDirectory", "textureTimes"}
    if workshop:
        required |= {"itemId", "key", "previewFile", "previewTime"}
    else:
        required |= {"character", "costume"}
    if not isinstance(recipe, dict) or required - recipe.keys():
        raise ValueError("EX Studio 对照配置缺少字段")
    model_id = recipe["modelId"]
    title = title or recipe["title"]
    origin = PureWindowsPath(recipe["originalProjectDirectory"])
    if not (isinstance(model_id, str) and re.fullmatch(r"[0-9]{1,20}", model_id)
            and valid_label(title) and origin.is_absolute()):
        raise ValueError("EX Studio 对照配置中的模型编号、标题或工程路径不正确")

    config = None
    cover = None
    avatar = ""
    if workshop:
        config = workshop_metadata(recipe, title)
        if cover_file is None or Path(cover_file).suffix.lower() != ".png":
            raise ValueError("EX Studio 工坊包对照导出需要同一张 PNG 封面")
        cover = read_layer_image(cover_file)
        avatar = member_id("avatar.png")

    textures = refs.get("Textures", [])
    if len(textures) != len(recipe["textureTimes"]):
        raise ValueError("EX Studio 对照配置中的贴图时间数量不匹配")
    texture_times = dict(zip(map(clean_reference, textures), recipe["textureTimes"], strict=True))
    source_times = recipe.get("sourceTimes", {})
    archive_times = recipe.get("archiveTimes", {})
    graph = ModelGraph(origin, files, model_file.name, model)
    graph.visit(model_file.name)
    if files.keys() - graph.editor_only - {member.relative for member in graph.members.values()}:
        raise ValueError("EX Studio 对照导出发现尚未验证的原生资源引用")
    model_path = graph.model_member(model_file.name)
    stamp = recipe["exportTime"]
    inner_stamp = recipe.get("innerExportTime", stamp)
    character = "character" if workshop else recipe["character"]
    costume = "costume" if workshop else recipe["costume"]
    version = "1.0" if workshop else recipe.get("version", "1.0")
    if not all(valid_label(label) for label in (character, costume, version)):
        raise ValueError("EX Studio 对照配置中的角色名、服装名或版本不正确")
    manifest = {
        "type": "STM_1_0" if workshop else "STD2_0", "name": title, "id": model_id,
        "encrypt": "true" if workshop else "", "version": version,
        "list": [{"id": "", "character": character, "avatar": avatar,
                  "costume": [{"name": costume, "path": model_path}]}],
    }
    seed_prefix = model_id + config["fileId"] if workshop else model_id
    seed_suffix = config["metaData"] if workshop else ""

    def masked(name, value):
        return decode_chunk(value, member_mask(seed_prefix + name + seed_suffix))

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        root = Path(temporary)
        inner = root / (config["lpkFile"] if workshop else "model.lpk")
        with ZipFile(inner, "w", allowZip64=False) as archive:
            for member in graph.members.values():
                if member.model_json is not None:
                    value, modified = member.model_json, inner_stamp
                else:
                    source = files[member.relative]
                    modified = datetime.fromtimestamp(source.stat().st_mtime)
                    if member.texture:
                        value = padded_texture(source)
                        modified = texture_times.get(member.relative, inner_stamp)
                    else:
                        value = source.read_bytes()
                modified = archive_times.get(member.name, source_times.get(member.relative, modified))
                stored_entry(archive, member.name, masked(member.name, value), modified)
            if cover is not None:
                stored_entry(archive, avatar, cover, inner_stamp)
            stored_entry(archive, META, compact(manifest), inner_stamp)
        staged = root / "workshop.wpk"
        if not workshop:
            inner.replace(output)
            return output
        prefix = config["fileId"] + "/"
        with ZipFile(staged, "w", allowZip64=False) as archive:
            preview_entry = (prefix + config["previewFile"], cover, recipe["previewTime"])
            model_entry = (prefix + inner.name, inner.read_bytes(), stamp)
            members = (preview_entry, model_entry) if recipe.get("previewFirst", True) else (model_entry, preview_entry)
            for entry in members:
                stored_entry(archive, *entry)
            stored_entry(archive, prefix + "config.json", compact(config), recipe.get("configTime", stamp))
        staged.replace(output)
    return output
