"""Read ViewerEX containers and convert their declared data to the mobile protocol."""

from contextlib import contextmanager
from copy import copy
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
import uuid
import zipfile

from role_builder import (ASSETS, AUDIO, CONTROL_DIR, CONTROL_MANIFEST, FORMAT, JSON_LIMIT, MAX_BYTES, MODEL, VIEWER_META, clean_reference,
                          collect_files, extension, from_folder, json_bytes, motion_duration, normalize_model, pack, read_json, safe,
                          text, verify, verify_archive, write_archive)
from role_layers import (MAX_IMAGE_BYTES, MAX_LAYER_BYTES, MAX_LAYER_PIXELS, MAX_OVERRIDE_BYTES, MAX_OVERRIDE_TOTAL,
                         override_paths, read_layer_image, validate_layer_image, validate_layers)


MEMBER_LIMIT = 20_000
CHUNK = 1024 * 1024
META = VIEWER_META
WORKSHOP_CONTROL_VERSION = 4
WORKSHOP_CATALOG = CONTROL_DIR + "catalog.json"
CONFIG_DIR = "LovePetConfig/"
PORTABLE_FORMAT = "lovepet-portable"
PORTABLE_SUFFIXES = {".zip", ".lpk"}
PORTABLE_SESSION = CONFIG_DIR + "session.json"
PORTABLE_MANIFEST = CONFIG_DIR + "manifest.json"
PORTABLE_PERFORMANCES = CONFIG_DIR + "performances.json"
PORTABLE_WALLPAPERS = CONFIG_DIR + "wallpapers.json"
PORTABLE_VOICES = CONFIG_DIR + "voices/"
PORTABLE_MEDIA = CONFIG_DIR + "wallpaper-media/"
PORTABLE_STATE_LIMIT = 512 * 1024
PORTABLE_MEDIA_LIMIT = 64 * 1024 * 1024
PORTABLE_VIEWER_MODEL = re.compile(r"lp-viewer-[0-9]+\.model3?\.json")
PORTABLE_MODEL_ASSETS = ASSETS | {"skel", "atlas"}
MODEL_LIMIT = 384
WORKSHOP_MODEL_LINK = re.compile(r"(?:^|;)\s*(?:add_submodel|change_cos|change_model)\s+((?:\\ |[^\s;])+)")
MENU_NAMES = {"menu", "uimain", "openmenu", "showmenu", "tapmenu", "hitareamenu", "菜单", "打开菜单", "主菜单"}
TOUCH_COMMANDS = {"action", "expression", "voice", "costume", "reset"}


def configuration_member(name):
    return any(part.casefold() in {"lovepetconfig", "lovepetcontrol"}
               for part in name.replace("\\", "/").split("/")[:-1])


def members(archive, *, native_only=False):
    result, seen, size = {}, set(), 0
    for member in archive.infolist():
        if native_only and configuration_member(member.filename):
            continue
        name = safe(member.filename.removesuffix("/"))
        if member.is_dir():
            continue
        if len(seen) >= MEMBER_LIMIT or name.lower() in seen:
            raise ValueError("模型包包含重复或过多的文件")
        seen.add(name.lower())
        size += member.file_size
        if size > MAX_BYTES:
            raise ValueError("模型包解压后超过 2 GB")
        result[name] = member
    return result


def archive_json(archive, name, limit=JSON_LIMIT):
    if archive.getinfo(name).file_size > limit:
        raise ValueError(f"模型配置过大 {name}")
    return json.loads(archive.read(name).decode("utf-8-sig"))


def is_portable_archive(names):
    return PORTABLE_MANIFEST in names and PORTABLE_SESSION in names


def verify_portable(archive, *, lpk=False):
    manifest = archive_json(archive, PORTABLE_MANIFEST)
    if manifest.get("format") != PORTABLE_FORMAT or type(manifest.get("version")) is not int or manifest["version"] != 1:
        raise ValueError("无法识别 LuvPet 分享包版本")
    files = members(archive)
    native = META in files
    if lpk or native:
        if not native:
            raise ValueError("分享 LPK 缺少标准 ViewerEX 索引")
        index = archive_json(archive, META)
        if index.get("type") != "STD2_0" or index.get("encrypt") != "false":
            raise ValueError("分享 LPK 缺少标准 ViewerEX 索引")
        costumes = index["list"][0]["costume"]
        if not costumes or any(item["path"] not in files or not PORTABLE_VIEWER_MODEL.fullmatch(item["path"]) for item in costumes):
            raise ValueError("分享 LPK 缺少有效的 ViewerEX 模型入口")
    model_files, media = set(), set()
    for path, entry in files.items():
        ext = extension(path)
        if path in {PORTABLE_MANIFEST, PORTABLE_SESSION, PORTABLE_PERFORMANCES, PORTABLE_WALLPAPERS}:
            continue
        if native and (path in {META, "lp-viewer-transparent.png"} or PORTABLE_VIEWER_MODEL.fullmatch(path)):
            continue
        if path.startswith("model/") and ext in PORTABLE_MODEL_ASSETS:
            relative = path.removeprefix("model/")
            if relative.startswith(("plain/", "assets/")) or MODEL.fullmatch(relative):
                model_files.add(relative)
                continue
        if path.startswith(PORTABLE_VOICES) and ext in AUDIO and entry.file_size <= PORTABLE_MEDIA_LIMIT:
            continue
        if path.startswith(PORTABLE_MEDIA) and ext in {"png", "jpg", "webp", "mp4"} and entry.file_size <= PORTABLE_MEDIA_LIMIT:
            media_id = path.removeprefix(PORTABLE_MEDIA).rsplit(".", 1)[0]
            if re.fullmatch(r"[a-z0-9-]{1,80}", media_id) and media_id not in media:
                media.add(media_id)
                continue
        raise ValueError(f"分享包包含无效文件 {path}")
    session = archive_json(archive, PORTABLE_SESSION)
    catalog = session["catalog"]
    costumes = catalog["costumes"]
    name = catalog["name"]
    if not isinstance(name, str) or not name.strip() or not isinstance(costumes, list) or not 0 < len(costumes) <= MODEL_LIMIT:
        raise ValueError("分享包缺少有效的模型或衣装")
    if session.get("viewerPackage") and "plain/viewer.json" not in model_files:
        raise ValueError("分享包缺少模型交互资料")
    for costume in costumes:
        path = costume["file"]
        if path not in model_files:
            raise ValueError(f"分享包缺少模型文件 {path}")
        model = archive_json(archive, "model/" + path)
        spine = model.get("type") == 9
        if spine != bool(costume.get("spine")):
            raise ValueError("Spine 模型类型与配置不一致")
        if spine:
            atlases = model.get("atlases")
            if not isinstance(atlases, list) or not 0 < len(atlases) <= 64:
                raise ValueError("Spine 图集配置无效")
            assets = [model["skeleton"]]
            for atlas in atlases:
                names, textures = atlas["tex_names"], atlas["textures"]
                if (not isinstance(names, list) or not isinstance(textures, list)
                        or not 0 < len(names) == len(textures) <= 64
                        or any(not isinstance(name, str) or not name for name in names)):
                    raise ValueError("Spine 图集页和贴图必须一一对应")
                assets.extend([atlas["atlas"], *textures])
        elif costume["cubism3"]:
            references = model["FileReferences"]
            assets = [references["Moc"], *references["Textures"]]
        else:
            assets = [model["model"], *model["textures"]]
        for asset in assets:
            asset = clean_reference(asset)
            if path.startswith("plain/") and not asset.startswith("plain/"):
                asset = "plain/" + asset
            if asset not in model_files:
                raise ValueError(f"分享包缺少模型素材 {asset}")
    voices = catalog.get("voices", [])
    uploaded = 0
    for voice in voices:
        path = voice["file"]
        private = path.startswith(PORTABLE_VOICES)
        if (private and path not in files) or (not private and path not in model_files):
            raise ValueError(f"分享包缺少语音文件 {path}")
        uploaded += private and not voice.get("archived")
    wallpapers = archive_json(archive, PORTABLE_WALLPAPERS, PORTABLE_STATE_LIMIT) if PORTABLE_WALLPAPERS in files else []
    for item in wallpapers:
        for layer in item["snapshot"]["scene"]:
            if "media" in layer and layer["media"] not in media:
                raise ValueError(f"分享包缺少壁纸素材 {layer['media']}")
    performances = archive_json(archive, PORTABLE_PERFORMANCES, PORTABLE_STATE_LIMIT) if PORTABLE_PERFORMANCES in files else {}
    groups = sum(len(value) if isinstance(value, list) else 1 for value in performances.get("groups", {}).values())
    return {"format": PORTABLE_FORMAT, "version": manifest["version"], "name": name,
            "costumes": len(costumes), "uploadedVoices": uploaded, "performances": groups, "wallpapers": len(wallpapers)}


def workshop_index(archive, files):
    indexes = [name for name in files if PurePosixPath(name).name == "config.json" and not configuration_member(name)]
    if "config.json" in files:
        indexes = ["config.json"]
    if len(indexes) != 1:
        raise ValueError("WPK 缺少唯一的 config.json")
    index = indexes[0]
    return index, archive_json(archive, index)


def workshop_cover_precedes_model(source):
    with zipfile.ZipFile(source) as archive:
        files = members(archive, native_only=True)
        index, config = workshop_index(archive, files)
        prefix = index.removesuffix("config.json")
        cover = prefix + clean_reference(config["previewFile"])
        model_name = clean_reference(config["lpkFile"])
        model = prefix + model_name if prefix + model_name in files else model_name
        if cover not in files or model not in files:
            raise ValueError("WPK 对照包缺少封面或模型")
        names = list(files)
        return names.index(cover) < names.index(model)


def write_workshop_archive(output, files, stored, prefix, config):
    # ViewerEX extracts WPK members into its shared workshop directory and lists items in subfolders.
    if not prefix:
        candidates = (str(config.get("fileId") or ""), PurePosixPath(config["lpkFile"]).stem)
        item = next((value for value in candidates if re.fullmatch(r"[0-9]{1,20}", value)), "")
        if item:
            folder = item + "/"
            files = {folder + name: data for name, data in files.items()}
            stored = tuple(folder + name for name in stored)
    write_archive(output, files, stored=stored)


class WorkshopContents:
    """View the model LPK and its sibling control directory without copying the model files."""

    def __init__(self, inner, outer, control, prefix, index, lpk):
        self.inner = inner
        self.outer = outer
        directories = {name[len(prefix):].split("/", 1)[0] + "/" for name in control}
        if len(directories) != 1:
            raise ValueError("WPK 中存在两份 LuvPet 配置目录")
        self.directory = directories.pop()
        self.control = {CONTROL_DIR + name[len(prefix + self.directory):]: name for name in control}
        self.index = index
        self.lpk = lpk
        if CONTROL_MANIFEST not in self.control:
            raise ValueError("WPK 控制目录缺少清单")
        if self.control.keys() & set(inner.namelist()):
            raise ValueError("WPK 的控制目录和内嵌 LPK 存在同名文件")

    def getinfo(self, name):
        if name not in self.control:
            return self.inner.getinfo(name)
        info = copy(self.outer.getinfo(self.control[name]))
        info.filename = name
        return info

    def namelist(self):
        return [*self.inner.namelist(), *self.control]

    def infolist(self):
        return [*self.inner.infolist(), *(self.getinfo(name) for name in self.control)]

    def open(self, name):
        if isinstance(name, zipfile.ZipInfo):
            name = name.filename
        return self.outer.open(self.control[name]) if name in self.control else self.inner.open(name)

    def read(self, name):
        with self.open(name) as source:
            return source.read()


@contextmanager
def open_role_archive(path, workshop=None, preview=None, *, native_only=False):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in {".zip", ".lpk", ".wpk"} or path.stat().st_size > MAX_BYTES:
        raise ValueError("请选择不超过 2 GB 的 ZIP、LPK 或 WPK")
    with zipfile.ZipFile(path) as archive:
        workshop_zip = suffix == ".zip" and not is_portable_archive(archive.namelist()) and any(
            name == manifest or name.endswith("/" + manifest)
            for name in archive.namelist() for manifest in (CONTROL_MANIFEST, CONFIG_DIR + "manifest.json")
        ) and any(extension(name) == "lpk" for name in archive.namelist())
        if suffix != ".wpk" and not workshop_zip:
            yield archive, suffix
            return
        files = members(archive, native_only=native_only)
        index, config = workshop_index(archive, files)
        prefix = index.removesuffix("config.json")
        lpk_name = clean_reference(config["lpkFile"])
        nested = prefix + lpk_name
        if extension(lpk_name) != "lpk" or (nested not in files and lpk_name not in files):
            raise ValueError("WPK 没有可用的 LPK 成员")
        if workshop is not None:
            workshop.update(config)
        if preview is not None and config.get("previewFile"):
            cover = prefix + clean_reference(config["previewFile"])
            if cover in files and files[cover].file_size <= JSON_LIMIT:
                preview.append(archive.read(cover))
        profile = prefix + CONFIG_DIR + "profile/"
        control = [] if native_only else [name for name in files if name.startswith((prefix + CONTROL_DIR, prefix + CONFIG_DIR))
                                         and not name.startswith(profile)]
        with tempfile.TemporaryFile() as packed:
            with archive.open(nested if nested in files else lpk_name) as incoming:
                shutil.copyfileobj(incoming, packed, CHUNK)
            packed.seek(0)
            with zipfile.ZipFile(packed) as inner:
                yield (WorkshopContents(inner, archive, control, prefix, index, nested if nested in files else lpk_name)
                       if control else inner), ".lpk"


def member_sha256(archive, name):
    with archive.open(name) as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_workshop_controls(archive, manifest):
    if (not isinstance(archive, WorkshopContents)
            or WORKSHOP_CATALOG not in archive.control
            or any(name.lower().startswith((CONTROL_DIR.lower(), CONFIG_DIR.lower())) for name in archive.inner.namelist())):
        raise ValueError("工坊版控制目录必须位于 WPK 外层")
    if (manifest.get("config_sha256") != member_sha256(archive.outer, archive.index)
            or manifest.get("lpk_sha256") != member_sha256(archive.outer, archive.lpk)):
        raise ValueError("工坊配置、LPK 或控制目录校验失败")
    catalog = archive_json(archive, WORKSHOP_CATALOG)
    validate_workshop_catalog(catalog, set(archive.inner.namelist()))
    replacements = override_paths(catalog.get("overrides", {}), set(archive.inner.namelist()))
    files = {"catalog.json", *validate_layers(catalog.get("layers", []))[1], *replacements}
    if set(archive.control) != {CONTROL_MANIFEST, *(CONTROL_DIR + name for name in files)}:
        raise ValueError("工坊扩展目录与图层引用不一致")
    if ("layers" in catalog or "overrides" in catalog) and archive.directory != CONFIG_DIR:
        raise ValueError("新版素材扩展需放在 LovePetConfig 目录")
    assets = files - {"catalog.json", *replacements}
    lengths = [archive.getinfo(CONTROL_DIR + name).file_size for name in replacements]
    if sum(lengths) > MAX_OVERRIDE_TOTAL or any(not 0 < length <= MAX_OVERRIDE_BYTES for length in lengths):
        raise ValueError("替换素材超过大小限制")
    size = pixels = 0
    for name in assets:
        member = CONTROL_DIR + name
        length = archive.getinfo(member).file_size
        size += length
        if not 0 < length <= MAX_IMAGE_BYTES or size > MAX_LAYER_BYTES:
            raise ValueError(f"图层图片超出大小限制：{name}")
        pixels += validate_layer_image(archive.read(member), extension(name))
        if pixels > MAX_LAYER_PIXELS:
            raise ValueError("工坊图层图片合计超过 2400 万像素")
    hashes = {archive.directory + name: member_sha256(archive, CONTROL_DIR + name) for name in files}
    if manifest.get("files_sha256") != hashes:
        raise ValueError("工坊扩展目录素材校验失败")
    return {**catalog, "nativeWorkshop": True}


def validate_workshop_catalog(catalog, files):
    if not isinstance(catalog, dict) or set(catalog) - {"name", "game", "group", "costumeNames", "menuAreas", "touch", "layers", "overrides"}:
        raise ValueError("工坊控制目录含有不支持的字段")
    for key in ("name", "game", "group"):
        if not valid_label(catalog.get(key)):
            raise ValueError(f"工坊控制目录缺少有效的 {key}")
    names = catalog.get("costumeNames", {})
    if not isinstance(names, dict) or any(safe(name) != name or not valid_label(label) for name, label in names.items()):
        raise ValueError("工坊控制目录的衣装名称无效")
    menus = catalog.get("menuAreas", [])
    if not isinstance(menus, list) or len(menus) > 128 or not all(map(valid_label, menus)):
        raise ValueError("工坊控制目录的菜单区域无效")
    layer_ids, _ = validate_layers(catalog.get("layers", []))
    override_paths(catalog.get("overrides", {}), files)
    if "touch" in catalog:
        validate_workshop_touch(catalog["touch"], files, layer_ids)


def valid_label(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 200


def validate_workshop_touch(touch, files, layer_ids=()):
    if not isinstance(touch, dict) or len(touch) > MODEL_LIMIT:
        raise ValueError("工坊触控配置无效")
    for member, entry in touch.items():
        if member not in files or not isinstance(entry, dict):
            raise ValueError(f"工坊触控配置引用了无效的模型 {member}")
        if "tap" in entry and not valid_label(entry["tap"]):
            raise ValueError(f"工坊全身触控动作无效 {member}")
        areas = entry.get("areas")
        if not isinstance(areas, list) or len(areas) > 128:
            raise ValueError(f"工坊触控区域无效 {member}")
        for area in areas:
            if not isinstance(area, dict) or not valid_label(area.get("id")) or not valid_label(area.get("name")):
                raise ValueError(f"工坊触控区域缺少名称或编号 {member}")
            order = area.get("order", 0)
            triggers = set(area) & {"group", "menu", "type"}
            if type(order) is not int or abs(order) > 2**31 - 1 or len(triggers) != 1:
                raise ValueError(f"工坊触控动作或菜单映射无效 {member}")
            if ("menu" in triggers and area["menu"] is not True
                    or "group" in triggers and not valid_label(area["group"])):
                raise ValueError(f"工坊触控动作或菜单映射无效 {member}")
            if "type" in triggers:
                kind = area["type"]
                item = area.get("item")
                if kind == "layer":
                    if not isinstance(item, str) or item not in layer_ids:
                        raise ValueError(f"工坊触控引用了不存在的图层 {member}")
                elif not isinstance(kind, str) or kind not in TOUCH_COMMANDS or (
                        kind != "reset" and (type(item) is not int or not 0 <= item < 2**31)):
                    raise ValueError(f"工坊触控动作类别或编号无效 {member}")
            if "box" in area:
                box = area["box"]
                if (not isinstance(box, list) or len(box) != 4
                        or any(type(value) not in (int, float) or abs(value) > 10**7 or not math.isfinite(value) for value in box)
                        or box[0] >= box[2] or box[1] >= box[3]):
                    raise ValueError(f"工坊自定义触控框无效 {member}")


def role_manifest(archive):
    names = archive.namelist()
    for index in (CONTROL_MANIFEST, "manifest.json"):
        if index in names:
            return archive_json(archive, index)
    return {}


def legacy_folder(files):
    candidates = {str(PurePosixPath(name).parent.parent) for name in files
                  if name.endswith(("ControlPanel/library.json", "Preview/library.json"))}
    if len(candidates) != 1:
        raise ValueError("ZIP 缺少唯一的 旧版角色索引")
    root = candidates.pop()
    return "" if root == "." else root + "/"


def authoring_root(files):
    indexes = [path for path in files if re.fullmatch(r"(?:[^/]+/)?role\.json", path)]
    if len(indexes) > 1:
        raise ValueError("一个素材 ZIP 只能包含一个 role.json")
    return indexes[0].removesuffix("role.json") if indexes else None


def read_viewer_meta(archive, files):
    name = META if META in files else "config.mlve"
    meta = archive_json(archive, name)
    if meta.get("type") not in {"STD2_0", "STM_1_0"}:
        raise ValueError(f"暂不支持此 LPK 类型 {meta.get('type', '未知')}")
    return meta


def wardrobe_paths(meta, files):
    result = {}
    for role in meta.get("list", []):
        for costume in role.get("costume", []):
            if costume.get("path"):
                result[clean_reference(costume["path"])] = text(costume.get("name"))
    if not result:
        result = {name: "" for name in files if name.lower().endswith((".model3.json", ".model.json"))}
    if not result:
        raise ValueError("LPK 没有模型入口")
    return result


def member_mask(seed):
    # ViewerEX STD2_0 / STM_1_0 member encoding, also used by DesktopPet's importer.
    key = 0
    for character in seed:
        key = (key * 31 + ord(character)) & 0xFFFFFFFF
    stream = bytearray()
    for _ in range(1024):
        key = ((2531011 + 214013 * key) >> 16) & 0xFFFF
        stream.append(key & 255)
    return bytes(stream)


def decode_chunk(data, mask):
    if not mask:
        return data
    repeated = (mask * ((len(data) + 1023) // 1024))[:len(data)]
    return (int.from_bytes(data, "little") ^ int.from_bytes(repeated, "little")).to_bytes(len(data), "little")


def make_mask(path, archive, meta, workshop, first):
    if str(meta.get("encrypt", True)).lower() == "false":
        if meta["type"] == "STM_1_0":
            with archive.open(first) as stream:
                if not stream.read(128).lstrip(b"\xef\xbb\xbf \r\n\t").startswith(b"{"):
                    return lambda _: member_mask("")
        return lambda _: b""
    identity = str(meta.get("id", ""))
    if not identity or len(identity) > 128:
        raise ValueError("LPK 缺少有效的模型编号")
    if meta["type"] == "STD2_0":
        return lambda name: member_mask(identity + name)
    if not workshop:
        sidecar = path.parent / "config.json"
        if not sidecar.is_file() or sidecar.stat().st_size > JSON_LIMIT:
            raise ValueError("创意工坊 LPK 需要同目录 config.json，或直接使用完整 WPK")
        workshop = read_json(sidecar)
    file_id = str(workshop.get("fileId") or PurePosixPath(workshop.get("lpkFile", "")).stem)
    tag = workshop.get("metaData", "")
    if not re.fullmatch(r"[0-9]{1,24}", file_id) or not isinstance(tag, str) or not 0 < len(tag) <= 256:
        raise ValueError("创意工坊模型配置缺少有效的物品编号或元数据")
    return lambda name: member_mask(identity + file_id + name + tag)


def workshop_touch(path, archive, files, meta, workshop, extra_menus):
    """Copy trigger declarations into the control layer, keeping playback resources in the LPK."""
    pending = dict.fromkeys(wardrobe_paths(meta, files))
    if len(pending) > MODEL_LIMIT:
        raise ValueError("工坊模型入口过多")
    mask_for = make_mask(path, archive, meta, workshop, next(iter(pending)))
    examined = set()
    controls = {}

    def normalize(value):
        return re.sub(r"#\d+$", "", re.sub(r"[\s_-]", "", value.lower()))

    menus = MENU_NAMES | {normalize(name) for name in extra_menus}
    while pending:
        name = next(iter(pending))
        del pending[name]
        examined.add(name)
        if name not in files or files[name].file_size > JSON_LIMIT:
            raise ValueError(f"找不到工坊模型配置或文件过大 {name}")
        model = json.loads(decode_chunk(archive.read(name), mask_for(name)).decode("utf-8-sig"))
        modern = "FileReferences" in model
        refs = model["FileReferences"] if modern else model
        options = model.get("Options" if modern else "options") or {}
        if text(options.get("Id" if modern else "id")).endswith("_menu"):
            continue
        groups = refs.get("Motions" if modern else "motions") or {}
        groups_by_name = {}
        for group, rows in groups.items():
            groups_by_name.setdefault(normalize(group), group)
            for row in rows[:512] if isinstance(rows, list) else ():
                command = row.get("Command" if modern else "command") if isinstance(row, dict) else None
                if not isinstance(command, str):
                    continue
                for match in WORKSHOP_MODEL_LINK.finditer(command):
                    member = match[1].replace("\\ ", " ")
                    if member in files and member not in examined and member not in pending:
                        if len(pending) + len(examined) >= MODEL_LIMIT:
                            raise ValueError("工坊模型的子模型过多")
                        pending[member] = None
        areas = []
        for row in (model.get("HitAreas" if modern else "hit_areas") or [])[:128]:
            if not isinstance(row, dict):
                continue
            identifier = row.get("Id" if modern else "id")
            if not valid_label(identifier):
                continue
            label = text(row.get("Name" if modern else "name")) or identifier
            group = text(row.get("Motion" if modern else "motion")) or groups_by_name.get("tap" + normalize(label)) or groups_by_name.get(normalize(label), "")
            order = row.get("Order" if modern else "order")
            area = {"id": identifier, "name": label[:200],
                    "order": order if type(order) is int and abs(order) < 2**31 else 0}
            if row.get("IgnoreVisibility", row.get("ignore_visibility")) in (True, 1, "true", "1"):
                area["ignoreVisibility"] = True
            if any(normalize(value) in menus for value in (identifier, label, group)):
                area["menu"] = True
            elif valid_label(group):
                area["group"] = group
            else:
                continue
            areas.append(area)
        tap = groups_by_name.get("tap") or (groups_by_name.get("tapbody") if not areas else None)
        if areas or valid_label(tap):
            controls[name] = {"areas": areas}
            if valid_label(tap):
                controls[name]["tap"] = tap
    return controls


def asset_ending(prefix, kind):
    if kind == "texture":
        if prefix.startswith(b"\x89PNG\r\n\x1a\n"):
            return ".png"
        if prefix.startswith(b"\xff\xd8\xff"):
            return ".jpg"
        if prefix[:4] == b"RIFF" and prefix[8:12] == b"WEBP":
            return ".webp"
    elif kind == "sound":
        if prefix[:4] == b"RIFF" and prefix[8:12] == b"WAVE":
            return ".wav"
        if prefix.startswith(b"OggS"):
            return ".ogg"
        if prefix.startswith(b"fLaC"):
            return ".flac"
        if prefix[4:8] == b"ftyp":
            return ".m4a"
        if prefix.startswith(b"ID3") or len(prefix) > 1 and prefix[0] == 255 and prefix[1] & 224 == 224:
            return ".mp3"
    elif kind in {".moc", ".moc3"}:
        if prefix.startswith(b"MOC3" if kind == ".moc3" else b"moc"):
            return kind
    elif kind == ".mtn":
        if prefix.strip() and b"\0" not in prefix:
            return kind
    elif prefix.lstrip(b"\xef\xbb\xbf \r\n\t").startswith(b"{"):
        return kind
    raise ValueError(f"无法识别模型素材类型 {kind}")


def viewer_to_files(path, archive, files, workshop, root, runtime, *, legacy):
    from migrate_libraries import distinct, tracks
    meta = read_viewer_meta(archive, files)
    paths = wardrobe_paths(meta, files)
    mask_for = make_mask(path, archive, meta, workshop, next(iter(paths)))
    cached, voices, models = {}, [], {}

    def asset(reference, kind):
        name = clean_reference(reference)
        if name not in files:
            raise ValueError(f"LPK 缺少引用文件 {name}")
        key = (name, kind)
        if key in cached:
            return cached[key]
        with archive.open(name) as read:
            mask = mask_for(name)
            block = decode_chunk(read.read(CHUNK), mask)
            suffix = asset_ending(block[:4096], kind)
            target = "assets/viewer/" + hashlib.sha256((name + "|" + kind).encode("utf-8")).hexdigest()[:24] + suffix
            file = root / target
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("wb") as stream:
                stream.write(block)
                while block := read.read(CHUNK):
                    stream.write(decode_chunk(block, mask))
        cached[key] = target
        return target

    title = text(workshop.get("title")) or text(meta.get("name")) or path.stem
    identity = "viewer_" + hashlib.sha256((str(meta.get("id")) + "|" + title).encode("utf-8")).hexdigest()[:24]
    catalog = {"id": identity, "name": title, "game": "Live2D", "group": "ViewerEX", "costumes": [], "voices": [],
               "motionFadePolicy": "source"}
    for name, label in paths.items():
        member = files.get(name)
        if member is None or member.file_size > JSON_LIMIT:
            raise ValueError(f"LPK 模型配置缺失或过大 {name}")
        raw = json.loads(decode_chunk(archive.read(member), mask_for(name)).decode("utf-8-sig"))
        modern = "FileReferences" in raw
        original = raw["FileReferences"] if modern else raw
        moc, textures, motion, file_key, idle = (("Moc", "Textures", "Motions", "File", "Idle") if modern else
                                                  ("model", "textures", "motions", "file", "idle"))
        file_suffix = ".motion3.json" if modern else ".mtn"
        if not original.get(moc) or not original.get(textures):
            continue
        outfit_id = len(models) + 1
        model = normalize_model(raw, modern)
        refs = model["FileReferences"] if modern else model
        refs[moc] = asset(refs[moc], ".moc3" if modern else ".moc")
        refs[textures] = [asset(value, "texture") for value in refs[textures]]
        for field in ("Physics", "Pose") if modern else ("physics", "pose"):
            if field in refs:
                refs[field] = asset(refs[field], ".json")
        for row in refs.get(motion, {}).get(idle, []):
            row[file_key] = asset(row[file_key], file_suffix)
        model_file = f"{outfit_id:03d}_costume.model{'3' if modern else ''}.json"
        models[model_file] = model
        outfit = {"id": outfit_id, "name": label or PurePosixPath(name).stem.removesuffix(".model3").removesuffix(".model"),
                  "file": model_file, "flag": f"costume_{outfit_id}", "cubism3": modern, "hitRegions": {}}
        actions = []
        for group, rows in original.get(motion, {}).items():
            for row in rows:
                source = row.get(file_key)
                if source:
                    target = asset(source, file_suffix)
                    number = len(actions)
                    action_name = text(row.get("Name" if modern else "name")) or f"{group} · {PurePosixPath(source).stem}"
                    actions.append({"id": number, "name": action_name, "file": target, "flag": f"action_{outfit_id}_{number}",
                                    "duration": motion_duration(root / target), "fadeIn": 1000, "fadeOut": 1000})
                sound = row.get("Sound" if modern else "sound")
                if sound:
                    target = asset(sound, "sound")
                    caption = text(row.get("Text" if modern else "text"))
                    number = len(voices)
                    voices.append({"id": number, "file": target, "name": caption or PurePosixPath(sound).stem,
                                   "caption": caption or "原包未提供字幕", "flag": f"voice_{number}", "costumeIds": [outfit_id]})
        expressions = []
        for row in original.get("Expressions" if modern else "expressions", []):
            source = row.get(file_key)
            if source:
                number = len(expressions)
                expressions.append({"id": number, "flag": f"expression_{outfit_id}_{number}",
                                    "name": text(row.get("Name" if modern else "name")) or PurePosixPath(source).stem,
                                    "file": asset(source, ".exp3.json" if modern else ".exp.json")})
        outfit["actions"] = tracks(actions, "actions", {}, lambda item: "")
        outfit["expressions"] = tracks(expressions, "expressions", {}, lambda item: "")
        catalog["costumes"].append(outfit)
    distinct(catalog["costumes"], lambda row: row["name"], lambda row: ["模型 " + row["file"]])
    catalog["voices"] = tracks(voices, "voices", {}, lambda voice: "")
    return catalog, collect_files(root, catalog, models, runtime or path.parent / "runtime", legacy=legacy)


def extract_member(archive, name, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    with archive.open(name) as incoming, output.open("wb") as target:
        shutil.copyfileobj(incoming, target, CHUNK)


def inspect_source(path):
    path = Path(path).resolve()
    workshop = {}
    with open_role_archive(path, workshop) as (archive, suffix):
        if suffix in PORTABLE_SUFFIXES and is_portable_archive(archive.namelist()):
            return verify_portable(archive, lpk=suffix == ".lpk")
        files = members(archive)
        manifest = role_manifest(archive)
        if manifest.get("format") == FORMAT:
            catalog = verify_archive(archive, suffix)
            if catalog.get("nativeWorkshop"):
                return {"format": FORMAT, "version": WORKSHOP_CONTROL_VERSION, "name": catalog["name"],
                        "base": read_viewer_meta(archive, files)["type"]}
            return {"format": FORMAT, "version": manifest["version"], "name": catalog["name"],
                    "costumes": len(catalog["costumes"]), "voices": len(catalog["voices"])}
        if suffix == ".zip" and META not in files:
            authored = authoring_root(files)
            if authored is not None:
                role = archive_json(archive, authored + "role.json")
                return {"format": "按协议整理的素材 ZIP", "name": role["name"], "id": role["id"]}
            prefix = legacy_folder(files)
            index = prefix + "ControlPanel/library.json"
            if index not in files:
                index = prefix + "Preview/library.json"
            roles = archive_json(archive, index)
            return {"format": "旧版 ZIP", "roles": [row["name"] for row in roles]}
        meta = read_viewer_meta(archive, files)
        return {"format": meta["type"], "name": text(workshop.get("title")) or meta.get("name", path.stem),
                "costumes": list(wardrobe_paths(meta, files))}


def convert_package(source, output, runtime=None, *, split=True, preview=None, controls=None, layers=None, overrides=None):
    from migrate_libraries import convert
    source = Path(source).resolve()
    output = Path(output).resolve()
    if source.suffix.lower() in PORTABLE_SUFFIXES:
        with zipfile.ZipFile(source) as archive:
            portable = is_portable_archive(archive.namelist())
            has_native_index = META in archive.namelist()
        if portable:
            if output.suffix.lower() not in PORTABLE_SUFFIXES or any(value is not None for value in (preview, controls, layers, overrides)):
                raise ValueError("LuvPet 分享包请完整保存为 ZIP 或 LPK，工坊 WPK 请使用原生底包制作")
            if output.suffix.lower() == ".lpk" and not has_native_index:
                raise ValueError("请在新版 LuvPet 导入这份早期分享 ZIP 后重新导出标准 LPK")
            catalog = verify(source)
            if source != output:
                output.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(dir=output.parent) as folder:
                    copy_path = Path(folder) / output.name
                    shutil.copyfile(source, copy_path)
                    copy_path.replace(output)
            return catalog
    custom = {}
    if controls is not None:
        if not split or source.suffix.lower() not in {".wpk", ".zip"} or output.suffix.lower() not in {".wpk", ".zip"}:
            raise ValueError("自定义控制需要原生工坊 WPK 或协议 ZIP，输出请选择 WPK 或 ZIP")
        controls = Path(controls)
        if controls.stat().st_size > JSON_LIMIT:
            raise ValueError("自定义控制配置过大")
        custom = read_json(controls)
        if not isinstance(custom, dict):
            raise ValueError("自定义控制必须是 JSON 对象")
    workshop = {}
    previews = []
    workshop_output = split and output.suffix.lower() in {".wpk", ".zip"}
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        with open_role_archive(source, workshop, previews if preview is None and output.suffix.lower() == ".wpk" else None) as (archive, suffix):
            files = members(archive)
            manifest = role_manifest(archive)
            native_control = manifest.get("format") == FORMAT and manifest.get("version") == WORKSHOP_CONTROL_VERSION
            native_workshop = native_control or (source.suffix.lower() == ".wpk" and manifest.get("format") != FORMAT)
            if any(value is not None for value in (controls, layers, overrides)) and not (native_workshop and workshop_output):
                raise ValueError("自定义控制需要原生工坊 WPK 或工坊兼容 WPK v4")
            if native_workshop and workshop_output:
                meta = read_viewer_meta(archive, files)
                catalog = verify_archive(archive, suffix) if native_control else {
                    "name": (text(workshop.get("title")) or text(meta.get("name")) or source.stem)[:200],
                    "game": "Live2D", "group": "ViewerEX",
                }
                # Finish with the original WPK after closing it, including for in-place updates on Windows.
                native_catalog = {**{key: value for key, value in catalog.items() if key != "nativeWorkshop"}, **custom}
                if layers is not None:
                    native_catalog["layers"], layer_assets = layers
                else:
                    _, images = validate_layers(native_catalog.get("layers", []))
                    layer_assets = {name: archive.read(CONTROL_DIR + name) for name in images} if images else {}
                if overrides is not None:
                    native_catalog["overrides"], override_assets = overrides
                else:
                    paths = override_paths(native_catalog.get("overrides", {}), files)
                    override_assets = {name: archive.read(CONTROL_DIR + name) for name in paths}
                validate_workshop_catalog(native_catalog, files)
                if "touch" not in native_catalog and layers is None and overrides is None and not native_control:
                    native_catalog["touch"] = workshop_touch(source, archive, files, meta, workshop, native_catalog.get("menuAreas", []))
                validate_workshop_catalog(native_catalog, files)
            elif manifest.get("format") == FORMAT and not native_workshop:
                catalog = verify_archive(archive, suffix)
                separated = CONTROL_MANIFEST in files
                payload = {}
                for name in manifest["files_sha256"]:
                    if name != "config.mlve" or separated:
                        extract_member(archive, name, root / name)
                        file = root / name
                        payload[name] = file.read_bytes() if name == CONTROL_DIR + "catalog.json" else file
                if separated:
                    split = True
                else:
                    models = {item["file"]: read_json(root / item["file"]) for item in catalog["costumes"]}
                    payload = collect_files(root, catalog, models, legacy=not split)
            elif suffix == ".zip" and META not in files:
                prefix = authoring_root(files)
                if prefix is not None:
                    if preview is None and output.suffix.lower() == ".wpk":
                        cover = next((prefix + name for name in ("preview.png", "preview.jpg") if prefix + name in files), None)
                        if cover and files[cover].file_size <= JSON_LIMIT:
                            previews.append(archive.read(cover))
                    for name in files:
                        relative = name[len(prefix):]
                        if name.startswith(prefix) and (relative.startswith(("assets/", "runtime/")) or relative.endswith(
                                ("role.json", "renames.json", ".model.json", ".model3.json"))):
                            extract_member(archive, name, root / relative)
                    catalog, payload = from_folder(root, runtime, legacy=not split)
                else:
                    prefix = legacy_folder(files)
                    for name in files:
                        relative = name[len(prefix):]
                        if name.startswith(prefix) and (relative.startswith(("assets/", "ControlPanel/data/", "Preview/data/")) or relative.endswith((
                                "library.json", ".model.json", ".model3.json", "manifest.json", "source-lock.json",
                                "vendor/live2d.min.js", "vendor/live2dcubismcore.min.js"))):
                            extract_member(archive, name, root / relative)
                    catalog, payload = convert(root, lambda item, _, __, ___: "", legacy=not split)
            else:
                if native_control:
                    verify_archive(archive, suffix)
                catalog, payload = viewer_to_files(source, archive, files, workshop, root, runtime, legacy=not split)
        if native_workshop and workshop_output:
            if preview is not None:
                raise ValueError("工坊 WPK 沿用原包封面，制作工具只添加 LovePetConfig")
            write_workshop(source, output, native_catalog, layer_assets, override_assets)
            return verify(output)
        if preview is None and previews:
            preview = previews[0]
        pack(payload, output, split=split, preview=preview)
    return verify(output) if split else catalog


def strip_control(source, output):
    output = Path(output).resolve()
    if Path(source).suffix.lower() in PORTABLE_SUFFIXES:
        with zipfile.ZipFile(source) as archive:
            if is_portable_archive(archive.namelist()):
                raise ValueError("LuvPet 分享包请完整保留，导出通用包请选择原生工坊 WPK 或带 v4 配置的工坊包")
    if output.suffix.lower() == ".wpk":
        if Path(source).suffix.lower() not in {".wpk", ".zip"}:
            raise ValueError("请使用带控制目录的 WPK 或协议 ZIP 导出通用 WPK")
        return strip_workshop_control(source, output)
    if output.suffix.lower() not in {".zip", ".lpk"}:
        raise ValueError("通用底包的输出格式请选择 LPK、ZIP 或 WPK")
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        base = {}
        with open_role_archive(source) as (archive, suffix):
            if CONTROL_MANIFEST not in archive.namelist():
                raise ValueError("来源缺少 LovePetControl 目录，请先制作双应用包")
            catalog = verify_archive(archive, suffix)
            if catalog.get("nativeWorkshop"):
                raise ValueError("工坊兼容包去除控制目录后，请输出原生 WPK")
            for name in members(archive):
                if not name.startswith(CONTROL_DIR):
                    file = root / name
                    extract_member(archive, name, file)
                    base[name] = file
        write_archive(output, base)
    return output


def strip_workshop_control(source, output):
    with open_role_archive(source) as (archive, suffix):
        if isinstance(archive, WorkshopContents):
            verify_archive(archive, suffix)
        else:
            read_viewer_meta(archive, members(archive))
    return write_workshop(source, output)


def write_workshop(source, output, catalog=None, layer_assets=None, override_assets=None):
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        base = {}
        with zipfile.ZipFile(source) as archive:
            files = members(archive)
            index, config = workshop_index(archive, files)
            prefix = index.removesuffix("config.json")
            directories = (prefix + CONTROL_DIR, prefix + CONFIG_DIR)
            profile = prefix + CONFIG_DIR + "profile/"
            lpk = clean_reference(config["lpkFile"])
            lpk = prefix + lpk if prefix + lpk in files else lpk
            cover = prefix + clean_reference(config["previewFile"]) if config.get("previewFile") else None
            standard = tuple(name for name in (cover, lpk, index) if name in files)
            for name in dict.fromkeys((*standard, *files)):
                if not name.startswith(directories) or (catalog is not None and name.startswith(profile)):
                    file = root / name
                    extract_member(archive, name, file)
                    base[name] = file
            if catalog is not None:
                _, references = validate_layers(catalog.get("layers", []))
                layer_assets = layer_assets or {}
                if set(layer_assets) != references or sum(map(len, layer_assets.values())) > MAX_LAYER_BYTES:
                    raise ValueError("图层素材缺失或总大小超过 32 MiB")
                if sum(validate_layer_image(image, extension(name)) for name, image in layer_assets.items()) > MAX_LAYER_PIXELS:
                    raise ValueError("工坊图层图片合计超过 2400 万像素")
                override_assets = override_assets or {}
                if (set(override_assets) != set(catalog.get("overrides", {}).values())
                        or sum(map(len, override_assets.values())) > MAX_OVERRIDE_TOTAL
                        or any(not 0 < len(data) <= MAX_OVERRIDE_BYTES for data in override_assets.values())):
                    raise ValueError("替换素材缺失或超过大小限制")
                entries = {"catalog.json": json_bytes(catalog), **layer_assets, **override_assets}
                base[prefix + CONFIG_DIR + "manifest.json"] = json_bytes({
                    "format": FORMAT, "version": WORKSHOP_CONTROL_VERSION,
                    "config_sha256": hashlib.sha256(base[index].read_bytes()).hexdigest(),
                    "lpk_sha256": member_sha256(archive, lpk),
                    "files_sha256": {CONFIG_DIR + key: hashlib.sha256(data).hexdigest() for key, data in entries.items()},
                })
                base.update({prefix + CONFIG_DIR + key: data for key, data in entries.items()})
        write_workshop_archive(output, base, standard, prefix, config)
    return output


def load_layer_project(folder):
    folder = Path(folder)
    index = folder / "layers.json"
    if index.stat().st_size > JSON_LIMIT:
        raise ValueError("图层配置过大")
    layers = read_json(index)
    _, references = validate_layers(layers)
    if sum((folder / name).stat().st_size for name in references) > MAX_LAYER_BYTES:
        raise ValueError("图层素材总大小超过 32 MiB")
    return layers, {name: read_layer_image(folder / name) for name in references}


def read_workshop_layers(source):
    cover = []
    with open_role_archive(source, {}, cover) as (archive, suffix):
        if Path(source).suffix.lower() != ".wpk" and not isinstance(archive, WorkshopContents):
            raise ValueError("图层编辑请选择工坊 WPK 或工坊协议 ZIP")
        read_viewer_meta(archive, members(archive))
        if isinstance(archive, WorkshopContents):
            catalog = verify_archive(archive, suffix)
            if not catalog.get("nativeWorkshop"):
                raise ValueError("请先从这份角色包制作工坊底包，再编辑 LuvPet 图层")
            layers = catalog.get("layers", [])
            _, references = validate_layers(layers)
            return layers, {name: archive.read(CONTROL_DIR + name) for name in references}, next(iter(cover), None)
        return [], {}, next(iter(cover), None)


def create_authored_package(source, output, preview=None):
    source, output = Path(source).resolve(), Path(output).resolve()
    catalog, files = from_folder(source)
    files.pop("catalog.json")
    costumes = []
    for outfit in catalog["costumes"]:
        path = outfit["file"]
        model = json.loads(files[path])
        modern = outfit["cubism3"]
        refs = model["FileReferences"] if modern else model
        motion, expression, file, sound, name = ("Motions", "Expressions", "File", "Sound", "Name") if modern else (
            "motions", "expressions", "file", "sound", "name")
        motions = refs.setdefault(motion, {})
        for action in outfit["actions"]:
            track = {file: action["file"]}
            for field, key in (("fadeIn", "FadeInTime" if modern else "fade_in"),
                               ("fadeOut", "FadeOutTime" if modern else "fade_out")):
                if field in action:
                    track[key] = action[field] / 1000 if modern else action[field]
            motions.setdefault(action["name"], []).append(track)
        for voice in catalog["voices"]:
            motions.setdefault(voice["name"], []).append({sound: voice["file"], "Text" if modern else "text": voice["caption"]})
        if outfit["expressions"]:
            refs[expression] = [{name: row["name"], file: row["file"]} for row in outfit["expressions"] if row.get("file")]
        files[path] = json_bytes(model)
        costumes.append({"name": outfit["name"], "path": path})
    package_name = catalog["name"]
    identity = str(int(hashlib.sha256(catalog["id"].encode()).hexdigest()[:15], 16))
    files[META] = json_bytes({"type": "STD2_0", "encrypt": "false", "version": "1.0", "id": identity,
                              "name": package_name, "list": [{"id": "", "character": package_name,
                                                              "avatar": "", "costume": costumes}]})
    if output.suffix.lower() == ".lpk":
        write_archive(output, files)
        return output
    if preview is None:
        preview = next((source / name for name in ("preview.png", "preview.jpg") if (source / name).is_file()), None)
    with tempfile.TemporaryDirectory() as directory:
        lpk = Path(directory) / "model.lpk"
        write_archive(lpk, files)
        return create_workshop_base(lpk, output, preview, package_name)


def create_workshop_project(model, output, preview, title=None, *, model_data=None, exstudio_recipe=None,
                            native_workshop=False, workshop_details=None):
    model = Path(model).resolve()
    output = Path(output)
    if model.suffix.lower() != ".json":
        raise ValueError("请选择模型配置 JSON")
    if output.suffix.lower() not in {".lpk", ".wpk"}:
        raise ValueError("请选择 LPK 或 WPK 输出")
    root = model.parent
    files = {}
    pending = [model]
    visited = set()
    asset_types = {"json", "moc", "moc3", "mtn", "png", "jpg", "jpeg", "webp", *AUDIO}
    spine_asset_types = asset_types | {"skel", "atlas", "txt", "bytes", "bin"}
    path_token = re.compile(r"(?:\\ |[^\s;\\])+\.(?:json|moc3?|mtn|png|jpe?g|webp|wav|mp3|ogg|m4a|flac)(?=$|[\s;])", re.I)

    def include(name, origin, *, required=False, model_reference=False, spine=False):
        if not isinstance(name, str) or extension(name) not in (spine_asset_types if spine else asset_types):
            if required:
                raise ValueError(f"不支持的模型资源 {name}")
            return
        normalized = name.replace("\\ ", " ").replace("\\", "/")
        relative = Path(normalized)
        if relative.is_absolute() or relative.drive or ".." in relative.parts or any(char in normalized for char in '<>:"|?*\0'):
            if required:
                raise ValueError(f"模型资源需位于项目目录内 {name}")
            return
        candidates = [origin.parent / relative, root / relative]
        existing = next((candidate.resolve() for candidate in candidates if candidate.is_file()), None)
        if existing is None or not existing.is_relative_to(root):
            if required:
                raise ValueError(f"找不到模型资源 {name}")
            return
        member = safe(existing.relative_to(root).as_posix())
        if member.split('/')[0].lower() in {'lovepetconfig', 'lovepetcontrol', 'controlpanel', 'runtime'}:
            raise ValueError(f"模型底包引用了应用专有目录 {member}")
        files[member] = existing
        if (model_reference or existing.name.lower().endswith((".model3.json", ".model.json"))) and existing not in visited:
            pending.append(existing)

    def scan(value, origin, spine):
        if isinstance(value, dict):
            for key, child in value.items():
                key = key.lower()
                if spine and key == "file":
                    continue
                if isinstance(child, str) and key in {"moc", "model", "physics", "pose", "userdata", "displayinfo", "file", "sound"} and child:
                    include(child, origin, required=True, spine=spine)
                else:
                    scan(child, origin, spine)
                if isinstance(child, str) and key in {"command", "postcommand", "post_command"}:
                    for match in WORKSHOP_MODEL_LINK.finditer(child):
                        target = match[1]
                        if extension(target) == "json":
                            include(target, origin, required=True, model_reference=True)
        elif isinstance(value, list):
            for child in value:
                scan(child, origin, spine)
        elif isinstance(value, str):
            include(value, origin)
            if any(char.isspace() for char in value):
                for match in path_token.finditer(value):
                    include(match[0], origin)

    while pending:
        current = pending.pop()
        if current in visited:
            continue
        visited.add(current)
        if len(visited) > MODEL_LIMIT or current.stat().st_size > JSON_LIMIT:
            raise ValueError("模型配置过大或子模型过多")
        data = model_data if current == model and model_data is not None else read_json(current)
        if not isinstance(data, dict):
            raise ValueError(f"无法识别模型入口 {current.name}")
        refs = data.get("FileReferences", data)
        if not isinstance(refs, dict):
            raise ValueError(f"无法识别模型入口 {current.name}")
        spine = data.get("type") == 9
        if spine:
            include(data.get("skeleton"), current, required=True, spine=True)
            atlases = data.get("atlases")
            if not isinstance(atlases, list) or not atlases:
                raise ValueError(f"Spine 模型缺少图集 {current.name}")
            for atlas in atlases:
                if not isinstance(atlas, dict):
                    raise ValueError(f"Spine 图集格式无效 {current.name}")
                textures = atlas.get("textures")
                names = atlas.get("tex_names")
                if not isinstance(textures, list) or not textures or not isinstance(names, list) or len(names) != len(textures):
                    raise ValueError(f"Spine 图集与贴图页未对应 {current.name}")
                include(atlas.get("atlas"), current, required=True, spine=True)
                for texture in textures:
                    include(texture, current, required=True, spine=True)
        elif not any(key in refs for key in ("Moc", "model")):
            # Command carrier models can have no mesh of their own.
            if not any(key in data for key in ("FileReferences", "motions", "hit_areas")):
                raise ValueError(f"无法识别模型入口 {current.name}")
        files[safe(current.relative_to(root).as_posix())] = json_bytes(data) if current == model and model_data is not None else current
        if not spine:
            for texture in refs.get("Textures", refs.get("textures", [])):
                include(texture, current, required=True)
        scan(data, current, spine)
    if len(files) >= MEMBER_LIMIT or sum(len(file) if isinstance(file, bytes) else file.stat().st_size for file in files.values()) > MAX_BYTES:
        raise ValueError("源模型项目超过包大小限制")
    name = title or re.sub(r"(?:\.model3?)?\.json$", "", model.name, flags=re.I)
    if exstudio_recipe is not None or native_workshop or workshop_details:
        from workshop_native import export_native_project, workshop_recipe

        authored = model_data if model_data is not None else read_json(model)
        recipe = exstudio_recipe
        if recipe is None:
            if output.suffix.lower() != ".wpk" or not isinstance(authored.get("FileReferences"), dict):
                raise ValueError("原生工坊导出需要 Cubism 主模型和 WPK 输出")
            options = authored.get("Options") or {}
            native_title = title or options.get("Name") or authored.get("Name") or name
            recipe = workshop_recipe(model, authored, native_title, **(workshop_details or {}))
        return export_native_project(model, output, preview, authored, files, recipe, title)
    identity = str(int(hashlib.sha256((name + "/" + model.name).encode()).hexdigest()[:15], 16))
    files[META] = json_bytes({"type": "STD2_0", "encrypt": "false", "version": "1.0", "id": identity,
                              "name": name, "list": [{"id": "", "character": name, "avatar": "", "costume": [
                                  {"name": name, "path": model.name}]}]})
    if output.suffix.lower() == ".lpk":
        write_archive(output, files)
        return output
    with tempfile.TemporaryDirectory() as directory:
        lpk = Path(directory) / "model.lpk"
        write_archive(lpk, files)
        return create_workshop_base(lpk, output, preview, name)


def write_native_lpk(source, output, changes):
    """Produce a standalone ViewerEX LPK from an LPK or workshop WPK."""
    source, output = Path(source), Path(output)
    if source.suffix.lower() not in {".lpk", ".wpk"} or output.suffix.lower() != ".lpk":
        raise ValueError("请选择 WPK 或 LPK 输入，并导出为 LPK")
    output.parent.mkdir(parents=True, exist_ok=True)
    workshop = {}
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        staged = Path(directory) / "model.lpk"
        with open_role_archive(source, workshop, native_only=True) as (archive, _):
            files = members(archive, native_only=True)
            metadata = read_viewer_meta(archive, files)
            paths = wardrobe_paths(metadata, files)
            if len(paths) > MODEL_LIMIT or paths.keys() - files.keys() or changes.keys() - (files.keys() - {META, "config.mlve"}):
                raise ValueError("LPK 缺少模型入口或编辑素材")
            masks = make_mask(source, archive, metadata, workshop, next(iter(paths)))
            for model in paths:
                if files[model].file_size > JSON_LIMIT:
                    raise ValueError(f"模型配置过大 {model}")
                data = json.loads(decode_chunk(archive.read(files[model]), masks(model)).decode("utf-8-sig"))
                if not isinstance(data, dict):
                    raise ValueError(f"无法识别模型入口 {model}")
            metadata.update(type="STD2_0", encrypt="false")
            with zipfile.ZipFile(staged, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as output_archive:
                output_archive.writestr(META, json_bytes(metadata))
                for name, file in files.items():
                    if name in {META, "config.mlve"}:
                        continue
                    if name in changes:
                        output_archive.writestr(name, changes[name])
                        continue
                    mask = masks(name)
                    with archive.open(file) as incoming, output_archive.open(name, "w") as outgoing:
                        for chunk in iter(lambda: incoming.read(CHUNK), b""):
                            outgoing.write(decode_chunk(chunk, mask))
        if staged.stat().st_size > MAX_BYTES:
            raise ValueError("LPK 文件超过 2 GB")
        staged.replace(output)
    return output


def create_workshop_base(lpk, output, preview, title=None):
    lpk, output = Path(lpk).resolve(), Path(output).resolve()
    if lpk.suffix.lower() != ".lpk" or output.suffix.lower() != ".wpk" or lpk.stat().st_size > MAX_BYTES:
        raise ValueError("请选择 ViewerEX LPK 并输出为工坊 WPK")
    if preview is None or extension(str(preview)) not in {"png", "jpg", "jpeg"}:
        raise ValueError("请选择 PNG 或 JPG 工坊封面")
    with zipfile.ZipFile(lpk) as archive:
        names = members(archive)
        meta = read_viewer_meta(archive, names)
        if any(name.lower().startswith((CONFIG_DIR.lower(), CONTROL_DIR.lower())) for name in names):
            raise ValueError("请选择未附加 LuvPet 配置的原生 LPK")
        models = wardrobe_paths(meta, names)
        if any(name not in names for name in models):
            raise ValueError("LPK 的模型入口缺失")
        workshop = {}
        if meta["type"] == "STM_1_0" and str(meta.get("encrypt", True)).lower() != "false":
            sidecar = lpk.with_name("config.json")
            if not sidecar.is_file() or sidecar.stat().st_size > JSON_LIMIT:
                raise ValueError("加密工坊 LPK 需要原配套 config.json，也可以直接选择原 WPK")
            workshop = read_json(sidecar)
        first = next(iter(models))
        if names[first].file_size > JSON_LIMIT:
            raise ValueError("LPK 的模型配置过大")
        mask = make_mask(lpk, archive, meta, workshop, first)
        try:
            model = json.loads(decode_chunk(archive.read(names[first]), mask(first)).decode("utf-8-sig"))
        except (UnicodeError, json.JSONDecodeError) as error:
            raise ValueError("LPK 的模型配置无法读取，请检查配套 config.json") from error
        workshop_type = 7 if isinstance(model, dict) and model.get("type") == 9 else 0
    title = title or text(meta.get("name")) or lpk.stem
    if not valid_label(title):
        raise ValueError("工坊标题需包含 1 至 200 个字符")
    identity = uuid.uuid5(uuid.NAMESPACE_URL, "https://lovepet/workshop/" + str(meta.get("id") or title))
    item = str(workshop.get("fileId") or PurePosixPath(workshop.get("lpkFile", "")).stem or (10**18 + (identity.int & ((1 << 59) - 1))))
    cover_name = "preview.png" if extension(str(preview)) == "png" else "preview.jpg"
    config = {"file": "", "type": workshop_type, "stereoMode": 0, "author": "", "description": "", "metaData": str(identity),
              **workshop, "lpkFile": item + ".lpk", "previewFile": cover_name, "fileId": item, "title": title}
    files = {item + "/" + cover_name: read_layer_image(preview), item + "/" + config["lpkFile"]: lpk,
             item + "/config.json": json_bytes(config)}
    write_archive(output, files, stored=files)
    return output
