"""LuvPetTool builds and verifies LuvPet mobile role packages offline."""

import argparse
import hashlib
import json
import math
import re
import tempfile
import uuid
import zipfile
from pathlib import Path


FORMAT = "bandorilovepet-role"
VERSION = 1
CONTROL_DIR = "LovePetControl/"
CONTROL_MANIFEST = CONTROL_DIR + "manifest.json"
CONTROL_VERSION = 3
LEGACY_CONTROL_VERSION = 2
VIEWER_META = hashlib.md5(b"config.mlve").hexdigest()
MAX_BYTES = 2 * 1024**3
JSON_LIMIT = 12 * 1024**2
RUNTIME = {
    "runtime/live2dcubismcore.min.js": "913e10e881aa7abec8e65bbb8c2540db3fe9acf987c7537befa521f8a7f51009",
    "runtime/live2d.min.js": "e4ea1f18bdd44b65394ffd5a1bab16982e88757d45134d1bd0737c8a6b3ddd08",
}
IMAGE = {"png", "jpg", "jpeg", "webp"}
AUDIO = {"wav", "mp3", "ogg", "m4a", "flac"}
ASSETS = IMAGE | AUDIO | {"moc", "moc3", "json", "mtn"}
ACTION_REGIONS = ("body", "left", "right")
HIT_REGIONS = set(ACTION_REGIONS) | {"expression", "voice", "wardrobe", "menu"}
ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
FLAG = re.compile(r"[A-Za-z0-9_-]{1,128}")
MODEL = re.compile(r"[^/]+\.model3?\.json", re.IGNORECASE)
NUMBERING = re.compile(r"\s*[（(][0-9]+[）)]$")
WINDOWS_DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?", re.IGNORECASE)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def extension(name):
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def safe(name):
    if not isinstance(name, str) or any(not part or part.endswith((".", " ")) or WINDOWS_DEVICE.fullmatch(part)
                                         or re.search(r'[\\<>:"|?*\x00-\x1f]', part)
                                         for part in name.split("/")):
        raise ValueError(f"无效文件路径 {name!r}")
    return name


def clean_reference(name):
    name = name.replace("\\", "/")
    while name.startswith("./"):
        name = name[2:]
    return safe(name)


def text(value):
    return value.strip() if isinstance(value, str) else ""


def check_name(value, context, unique=None):
    name = text(value)
    if not name or (unique is not None and (name in unique or NUMBERING.search(name))):
        raise ValueError(f"{context}缺少名称、名称重复或使用了自动重名编号 {value!r}")
    if unique is not None:
        unique.add(name)
    return name


def normalize_model(raw, modern, renames=None):
    """Retain the fields LuvPet's Cubism loaders actually read."""
    original = raw["FileReferences"] if modern else raw
    moc, textures, motion, file_key, idle, start, command = (
        ("Moc", "Textures", "Motions", "File", "Idle", "Start", "PostCommand") if modern else
        ("model", "textures", "motions", "file", "idle", "start", "post_command")
    )
    groups = original.get(motion) or {}
    texture_paths = list(original[textures])
    startup = next(iter(groups.get(start) or []), {})
    for index, path in re.findall(r"replace_tex (\d+) ([^;\s]+)", startup.get(command, "")):
        if int(index) < len(texture_paths):
            texture_paths[int(index)] = path
    renames = renames or {}

    def reference(path):
        path = clean_reference(path)
        return renames.get(path, path)

    refs = {moc: reference(original[moc]), textures: [reference(path) for path in texture_paths]}
    for optional in ("Physics", "Pose") if modern else ("physics", "pose"):
        if original.get(optional):
            refs[optional] = reference(original[optional])
    idle_rows = groups.get(idle) or (groups.get("idle") if modern else None) or []
    idle_entry = next((row for row in idle_rows if isinstance(row, dict) and row.get(file_key)), None)
    if idle_entry:
        mapped = {file_key: reference(idle_entry[file_key])}
        fades = ("FadeIn", "FadeOut", "FadeInTime", "FadeOutTime") if modern else ("fade_in", "fade_out")
        mapped.update({key: idle_entry[key] for key in fades if key in idle_entry})
        refs[motion] = {idle: [mapped]}
    result = {"Version": 3, "FileReferences": refs} if modern else refs
    controllers, lip = ("Controllers", "LipSync") if modern else ("controllers", "lip_sync")
    lip_controller = (raw.get(controllers) or {}).get(lip)
    if modern:
        mouth_ids = list(dict.fromkeys(
            param for group in raw.get("Groups") or []
            if isinstance(group, dict) and group.get("Target") == "Parameter" and group.get("Name") == "LipSync"
            and isinstance(group.get("Ids"), list)
            for param in group["Ids"] if isinstance(param, str) and param.strip()
        ))
        if mouth_ids:
            result["Groups"] = [{"Target": "Parameter", "Name": "LipSync", "Ids": mouth_ids}]
            lip_controller = dict(lip_controller) if isinstance(lip_controller, dict) else {}
            items = lip_controller.pop("Items", None) or lip_controller.pop("items", [])
            matching = {}
            for row in items:
                if isinstance(row, dict):
                    param = row.get("Parameter") or row.get("Id") or row.get("id")
                    if param in mouth_ids:
                        matching.setdefault(param, []).append(row)
            lip_controller["Items"] = [row for param in mouth_ids for row in matching.get(
                param, [{"Id": param, "Input": 0, "Min": 0.0, "Max": 1.0}])]
            lip_controller.setdefault("Enabled", True)
    if lip_controller:
        result[controllers] = {lip: lip_controller}
    return result


def model_assets(model, modern):
    refs = model["FileReferences"] if modern else model
    yield refs["Moc" if modern else "model"], {"moc3" if modern else "moc"}
    textures = refs["Textures" if modern else "textures"]
    if not isinstance(textures, list) or not textures:
        raise ValueError("模型需要至少一张贴图")
    for file in textures:
        yield file, IMAGE
    for field in ("Physics", "Pose") if modern else ("physics", "pose"):
        if field in refs:
            yield refs[field], {"json"}
    for record in refs.get("Motions" if modern else "motions", {}).get("Idle" if modern else "idle", []):
        yield record["File" if modern else "file"], {"mtn", "json"}


def entries(items, kind):
    if not isinstance(items, list):
        raise ValueError(f"{kind}列表必须是 JSON 数组")
    ids, names, flags = set(), set(), set()
    for item in items:
        name = check_name(item.get("name"), kind, names)
        number = item.get("id")
        for identifier in (number, *item.get("aliasIds", [])):
            if type(identifier) is not int or not 0 <= identifier <= 2147483647 or identifier in ids:
                raise ValueError(f"{kind}编号无效或重复 {name}")
            ids.add(identifier)
        for flag in (item["flag"], *item.get("aliasFlags", [])):
            if not FLAG.fullmatch(flag) or flag in flags:
                raise ValueError(f"{kind}收藏标识无效或重复 {flag}")
            flags.add(flag)
        yield item


def referenced_assets(catalog, models):
    if not ID.fullmatch(catalog["id"]):
        raise ValueError("role.json 的 id 应为 1 到 80 位英文、数字、下划线或短横线")
    for property_name in ("name", "game", "group"):
        check_name(catalog.get(property_name), f"角色 {property_name}")
    if not catalog["costumes"]:
        raise ValueError("至少需要一件衣装")
    seen_models = set()
    for costume in entries(catalog["costumes"], "衣装"):
        file = costume["file"]
        modern = costume["cubism3"]
        if (file in seen_models or not MODEL.fullmatch(file) or type(modern) is not bool
                or modern != file.lower().endswith(".model3.json")):
            raise ValueError(f"衣装的模型文件无效 {file}")
        seen_models.add(file)
        yield from model_assets(models[file], modern)
        for kind, endings in (("actions", {"mtn", "json"}), ("expressions", {"json"})):
            for item in entries(costume[kind], kind):
                if kind == "actions" or item.get("file"):
                    yield item["file"], endings
                if kind == "actions":
                    regions = item["categories"]
                    if not isinstance(regions, list) or set(regions).difference(ACTION_REGIONS) or len(set(regions)) != len(regions):
                        raise ValueError(f"动作触发区无效 {item['name']}")
        for name, box in costume.get("hitRegions", {}).items():
            if (name not in HIT_REGIONS or not isinstance(box, list) or len(box) != 4
                    or any(type(value) not in (int, float) or not math.isfinite(value) for value in box)
                    or box[0] > box[2] or box[1] > box[3]):
                raise ValueError(f"衣装的触发区域坐标无效 {costume['name']} / {name}")
    for voice in entries(catalog["voices"], "语音"):
        yield voice["file"], AUDIO
        check_name(voice.get("caption"), "语音字幕")


def collect_files(root, catalog, models, runtime_folder=None, *, legacy=False):
    root = Path(root).resolve()
    files = {"catalog.json": json_bytes(catalog)}
    for name, model in models.items():
        files[safe(name)] = json_bytes(model)
    for name, endings in referenced_assets(catalog, models):
        safe(name)
        if not name.startswith("assets/") or extension(name) not in endings:
            raise ValueError(f"资源必须放在 assets 下，并使用正确扩展名 {name}")
        if name in files:
            continue
        path = (root / name).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"找不到资源 {name}")
        files[name] = path
    if legacy:
        names = list(RUNTIME) if any(not item["cubism3"] for item in catalog["costumes"]) else [next(iter(RUNTIME))]
        runtime_folder = Path(runtime_folder).resolve() if runtime_folder else root / "runtime"
        for name in names:
            path = (runtime_folder / Path(name).name).resolve()
            if not path.is_relative_to(runtime_folder) or not path.is_file() or path.stat().st_size > 512_000 or digest(path) != RUNTIME[name]:
                raise ValueError(f"缺少已支持的 Live2D 运行库，或其版本不符 {name}")
            files[name] = path
    return files


def digest(value):
    if isinstance(value, bytes):
        return hashlib.sha256(value).hexdigest()
    with value.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def control_files(files):
    catalog = json.loads(files["catalog.json"])
    models = {row["file"]: json.loads(files[row["file"]]) for row in catalog["costumes"]}
    base = set(models)
    for row in catalog["costumes"]:
        base.update(name for name, _ in model_assets(models[row["file"]], row["cubism3"]))
    payload = {name: data for name, data in files.items() if name in base}
    for name, data in files.items():
        if name.startswith("assets/") and name not in base:
            payload[CONTROL_DIR + name] = data
    tracks = [*catalog["voices"], *(track for outfit in catalog["costumes"] for kind in ("actions", "expressions")
                                    for track in outfit[kind])]
    for track in tracks:
        if track.get("file") and track["file"] not in base:
            track["file"] = CONTROL_DIR + track["file"]
    payload[CONTROL_DIR + "catalog.json"] = json_bytes(catalog)
    costumes = [{"name": outfit["name"], "path": outfit["file"]} for outfit in catalog["costumes"]]
    package_id = str(int(hashlib.sha256(catalog["id"].encode()).hexdigest()[:15], 16))
    payload[VIEWER_META] = json_bytes({"type": "STD2_0", "id": package_id, "name": catalog["name"],
        "encrypt": "false", "version": "1.0", "list": [{"id": "", "character": catalog["name"],
        "avatar": "", "costume": costumes}]})
    return payload


def pack_workshop(files, output, preview):
    if preview is None:
        raise ValueError("导出通用 WPK 需要一张 PNG 或 JPG 封面。")
    if isinstance(preview, Path):
        if preview.stat().st_size > JSON_LIMIT:
            raise ValueError("WPK 封面超过 12 MiB。")
        preview = preview.read_bytes()
    if len(preview) > JSON_LIMIT:
        raise ValueError("WPK 封面超过 12 MiB。")
    if preview.startswith(b"\x89PNG\r\n\x1a\n"):
        cover = "preview.png"
    elif preview.startswith(b"\xff\xd8\xff"):
        cover = "preview.jpg"
    else:
        raise ValueError("WPK 封面必须是 PNG 或 JPG。")
    catalog = json.loads(files[CONTROL_DIR + "catalog.json"])
    # Keep one stable ID per role while avoiding collisions with legacy WPK imports.
    identity = uuid.uuid5(uuid.NAMESPACE_URL, "https://lovepet/workshop/" + catalog["id"])
    item = str(10**18 + (identity.int & ((1 << 59) - 1)))
    lpk = item + ".lpk"
    config = {"lpkFile": lpk, "file": "", "previewFile": cover, "fileId": item, "type": 0, "stereoMode": 0,
              "title": catalog["name"], "author": "", "description": "", "metaData": str(identity)}
    prefix = item + "/"
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder) / lpk
        write_archive(base, {name: data for name, data in files.items() if not name.startswith(CONTROL_DIR)})
        # Match EX Studio's order and storage for the three members Android ViewerEX reads.
        workshop = {prefix + cover: preview, prefix + lpk: base, prefix + "config.json": json_bytes(config)}
        controls = {prefix + name: data for name, data in files.items() if name.startswith(CONTROL_DIR)}
        write_archive(output, {**workshop, **controls}, stored=workshop)


def pack(files, output, *, split=False, preview=None):
    output = Path(output)
    suffix = output.suffix.lower()
    if suffix not in {".zip", ".lpk", ".wpk"}:
        raise ValueError("输出格式请选择 ZIP、LPK 或 WPK")
    if not split and suffix == ".wpk":
        catalog = json.loads(files["catalog.json"])
        filename = catalog["id"] + ".lpk"
        with tempfile.TemporaryDirectory() as folder:
            embedded = Path(folder) / filename
            pack(files, embedded)
            write_archive(output, {"config.json": json_bytes({"title": catalog["name"], "lpkFile": filename}), filename: embedded})
        return
    if split:
        if CONTROL_DIR + "catalog.json" not in files:
            files = control_files(files)
        else:
            files = {name: data for name, data in files.items() if not name.startswith(CONTROL_DIR + "runtime/")}
    elif suffix == ".lpk":
        catalog = json.loads(files["catalog.json"])
        costumes = [{"name": outfit["name"], "path": outfit["file"]} for outfit in catalog["costumes"]]
        metadata = {"type": "STD2_0", "encrypt": False, "id": catalog["id"], "name": catalog["name"],
                    "list": [{"name": catalog["name"], "costume": costumes}]}
        files = dict(files, **{"config.mlve": json_bytes(metadata)})
    if len(files) >= 20_000 or len({key.lower() for key in files}) != len(files):
        raise ValueError("角色包的文件过多或存在大小写重名")
    size = sum(len(data) if isinstance(data, bytes) else data.stat().st_size for data in files.values())
    if size > MAX_BYTES:
        raise ValueError("角色包解压后超过 2 GB")
    hashes = {name: digest(files[name]) for name in sorted(files)}
    manifest = json_bytes({"format": FORMAT, "version": CONTROL_VERSION if split else VERSION, "files_sha256": hashes})
    if len(manifest) > JSON_LIMIT or any(len(value) > JSON_LIMIT for value in files.values() if isinstance(value, bytes)):
        raise ValueError("角色包索引或模型 JSON 过大")
    payload = {CONTROL_MANIFEST if split else "manifest.json": manifest, **{name: files[name] for name in hashes}}
    if split and suffix == ".wpk":
        pack_workshop(payload, output, preview)
    else:
        write_archive(output, payload)


def write_archive(output, files, *, stored=()):
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".partial", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
            for name, data in files.items():
                compression = zipfile.ZIP_STORED if name in stored else zipfile.ZIP_DEFLATED
                if isinstance(data, bytes):
                    archive.writestr(name, data, compress_type=compression)
                else:
                    if extension(name) in IMAGE | {"mp3", "m4a", "ogg", "flac", "lpk"}:
                        compression = zipfile.ZIP_STORED
                    archive.write(data, name, compress_type=compression, compresslevel=3)
        if temporary.stat().st_size > MAX_BYTES:
            raise ValueError("ZIP 文件超过 2 GB")
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)


def verify(path):
    from viewer_formats import open_role_archive
    with open_role_archive(Path(path)) as (archive, suffix):
        return verify_archive(archive, suffix)


def verify_archive(archive, suffix):
    if suffix in {".zip", ".lpk"}:
        from viewer_formats import is_portable_archive, verify_portable
        if is_portable_archive(archive.namelist()):
            return verify_portable(archive, lpk=suffix == ".lpk")
    members = [item for item in archive.infolist() if not item.is_dir()]
    names = [safe(item.filename) for item in members]
    if len(names) > 20_000 or len({name.lower() for name in names}) != len(names) or sum(item.file_size for item in members) > MAX_BYTES:
        raise ValueError("ZIP 文件过多、存在重名或解压后超过 2 GB")
    def load(name):
        if archive.getinfo(name).file_size > JSON_LIMIT:
            raise ValueError(f"模型 JSON 过大 {name}")
        return json.loads(archive.read(name).decode("utf-8-sig"))
    split = CONTROL_MANIFEST in names
    prefix = CONTROL_DIR if split else ""
    manifest_name = prefix + "manifest.json"
    catalog_name = prefix + "catalog.json"
    manifest = load(manifest_name)
    version = manifest.get("version")
    if split and manifest.get("format") == FORMAT:
        from viewer_formats import WORKSHOP_CONTROL_VERSION, verify_workshop_controls
        if type(version) is int and version == WORKSHOP_CONTROL_VERSION:
            return verify_workshop_controls(archive, manifest)
    supported = (LEGACY_CONTROL_VERSION, CONTROL_VERSION) if split else (VERSION,)
    if manifest.get("format") != FORMAT or type(version) is not int or version not in supported:
        raise ValueError("不是支持的手机版角色包")
    hashes = manifest["files_sha256"]
    if set(names) != set(hashes) | {manifest_name} or manifest_name in hashes:
        raise ValueError("ZIP 内容与 SHA-256 清单不一致")
    catalog = load(catalog_name)
    container = set()
    if split:
        config = load(VIEWER_META)
        if (config.get("type") != "STD2_0" or config.get("encrypt") != "false"
                or [path["path"] for role in config["list"] for path in role["costume"]]
                != [item["file"] for item in catalog["costumes"]]):
            raise ValueError("双应用包的 LPK 衣装入口无效")
        container.add(VIEWER_META)
    elif suffix == ".lpk":
        config = load("config.mlve")
        if config.get("type") != "STD2_0" or config.get("encrypt") is not False:
            raise ValueError("手机版 LPK 的容器配置无效")
        container.add("config.mlve")
    models = {item["file"]: load(item["file"]) for item in catalog["costumes"]}
    base = {name for item in catalog["costumes"] for name, _ in model_assets(models[item["file"]], item["cubism3"])}
    for file, endings in referenced_assets(catalog, models):
        directory = "assets/" if not split or file in base else CONTROL_DIR + "assets/"
        if file not in hashes or not file.startswith(directory) or extension(file) not in endings:
            raise ValueError(f"缺少引用资源或格式错误 {file}")
    if not catalog["costumes"]:
        raise ValueError("角色包至少需要一件衣装")
    runtime = {}
    if version < CONTROL_VERSION:
        if prefix + "runtime/live2dcubismcore.min.js" not in hashes:
            raise ValueError("旧版角色包缺少 Live2D 运行库")
        if any(not item["cubism3"] for item in catalog["costumes"]) and prefix + "runtime/live2d.min.js" not in hashes:
            raise ValueError("缺少 Cubism 2 运行库")
        runtime = {prefix + name: digest for name, digest in RUNTIME.items()}
    for name, expected in hashes.items():
        asset = (name.startswith("assets/") and (not split or name in base)) or (split and name.startswith(CONTROL_DIR + "assets/"))
        if name not in {catalog_name, *models, *runtime, *container} and not (asset and extension(name) in ASSETS):
            raise ValueError(f"角色包内不允许此文件 {name}")
        if name in runtime and (runtime[name] != expected or archive.getinfo(name).file_size > 512_000):
            raise ValueError(f"不支持的 Live2D 运行库 {name}")
        with archive.open(name) as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"文件校验失败 {name}")
    return catalog


def describe_catalog(catalog):
    if catalog.get("format") == "lovepet-portable":
        return (f"{catalog['name']} · LuvPet 分享包 · {catalog['costumes']} 件衣装 · "
                f"{catalog['uploadedVoices']} 条上传语音 · {catalog['performances']} 组演出 · {catalog['wallpapers']} 份壁纸")
    if catalog.get("nativeWorkshop"):
        return f"{catalog['name']} · 保留工坊触控"
    return f"{catalog['name']} · {len(catalog['costumes'])} 件衣装 · {len(catalog['voices'])} 条语音"


def named_file(path, suffix, kind):
    stem = path.name[:-len(suffix)]
    fields = stem.split("__")
    if len(fields) not in (2, 3) or not re.fullmatch(r"[0-9]{3}", fields[0]) or not text(fields[1]) or len(fields) == 3 and kind != "action":
        raise ValueError(f"文件名应为三位编号__显示名称{suffix} {path.name}")
    return fields[0], fields[1], fields[2] if len(fields) == 3 else ""


def motion_duration(path):
    if path.name.lower().endswith(".motion3.json"):
        result = float(read_json(path)["Meta"]["Duration"])
    else:
        source = path.read_text(encoding="utf-8-sig")
        rate = re.search(r"(?im)^\s*@?fps\s*=\s*([\d.]+)", source)
        rows = [row.partition("=")[2] for row in source.splitlines() if not row.startswith(("@", "#")) and "=" in row]
        frames = max((len(v.strip(", ").split(",")) for v in rows), default=0)
        result = frames / (float(rate[1]) if rate else 30)
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f"不能从动作读取有效时长 {path.name}")
    return result


def folder_items(root, directory, suffixes, kind, prefix):
    base = root / directory
    if not base.exists():
        return []
    result = []
    for path in sorted(base.iterdir()):
        suffix = next((ending for ending in suffixes if path.name.lower().endswith(ending)), None)
        if not path.is_file() or not suffix:
            if kind == "voice" and path.is_file() and path.suffix.lower() == ".txt":
                continue
            raise ValueError(f"{kind}目录有不支持的文件 {path.relative_to(root)}")
        number, name, region_field = named_file(path, suffix, kind)
        record = {"id": int(number), "name": name, "file": path.relative_to(root).as_posix(), "flag": prefix + number}
        if kind == "action":
            record["categories"] = region_field.split("-") if region_field else []
            record.update(duration=motion_duration(path), fadeIn=1000, fadeOut=1000)
        elif kind == "voice":
            caption = path.with_suffix(".txt")
            if not caption.is_file():
                raise ValueError(f"语音缺少同名 UTF-8 字幕 {caption.name}")
            record["caption"] = caption.read_text(encoding="utf-8-sig").strip()
        result.append(record)
    return result


def from_folder(root, runtime=None, *, legacy=False):
    root = Path(root).resolve()
    role = read_json(root / "role.json")
    catalog = {key: role[key] for key in ("id", "game", "group", "name")}
    catalog.update(motionFadePolicy="source", costumes=[], voices=[])
    mapping = root / "renames.json"
    renames = {clean_reference(old): clean_reference(new) for old, new in read_json(mapping).items()} if mapping.is_file() else {}
    models = {}
    for path in sorted(root.iterdir()):
        if not path.is_file() or not MODEL.fullmatch(path.name):
            continue
        modern = path.name.lower().endswith(".model3.json")
        suffix = ".model3.json" if modern else ".model.json"
        number, name, _ = named_file(path, suffix, "costume")
        models[path.name] = normalize_model(read_json(path), modern, renames)
        catalog["costumes"].append({"id": int(number), "name": name, "file": path.name,
            "flag": "costume_" + number, "cubism3": modern, "hitRegions": role.get("hitRegions", {}).get(number, {}),
            "actions": folder_items(root, f"assets/motions/{number}", (".motion3.json",) if modern else (".mtn",), "action", f"action_{number}_"),
            "expressions": folder_items(root, f"assets/expressions/{number}", (".exp3.json",) if modern else (".exp.json",), "expression", f"expression_{number}_")})
    outfit_ids = {f"{item['id']:03d}" for item in catalog["costumes"]}
    for folder in (root / "assets/motions", root / "assets/expressions"):
        if folder.is_dir():
            for directory in folder.iterdir():
                if not directory.is_dir() or directory.name not in outfit_ids:
                    raise ValueError(f"素材目录未对应任何衣装 {directory.relative_to(root)}")
    catalog["voices"] = folder_items(root, "assets/voices", tuple("." + name for name in sorted(AUDIO)), "voice", "voice_")
    return catalog, collect_files(root, catalog, models, runtime, legacy=legacy)


def build(source, output=None, runtime=None, *, split=True, preview=None):
    source = Path(source).resolve()
    output = Path(output).resolve() if output else source.parent / (source.name + ".zip")
    catalog, files = from_folder(source, runtime, legacy=not split)
    if split and output.suffix.lower() == ".wpk" and preview is None:
        preview = next((source / name for name in ("preview.png", "preview.jpg") if (source / name).is_file()), None)
    pack(files, output, split=split, preview=preview)
    if split:
        catalog = verify(output)
    return output, catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")
    create = sub.add_parser("pack", help="按文件夹规则生成单角色 WPK 或 LPK")
    create.add_argument("source", type=Path)
    create.add_argument("output", type=Path, nargs="?")
    create.add_argument("--runtime", type=Path, help=argparse.SUPPRESS)
    create.add_argument("--split-control", action="store_true", help=argparse.SUPPRESS)
    create.add_argument("--preview", type=Path, help="通用 WPK 使用的 PNG 或 JPG 封面")
    check = sub.add_parser("verify", help="验证手机版角色包")
    check.add_argument("source", type=Path)
    inspect = sub.add_parser("inspect", help="识别 WPK 或 LPK 的格式和内容")
    inspect.add_argument("source", type=Path)
    convert = sub.add_parser("convert", help="转换 WPK 或 LPK")
    convert.add_argument("source", type=Path)
    convert.add_argument("output", type=Path)
    convert.add_argument("--runtime", type=Path, help=argparse.SUPPRESS)
    convert.add_argument("--split-control", action="store_true", help=argparse.SUPPRESS)
    convert.add_argument("--preview", type=Path, help="通用 WPK 使用的 PNG 或 JPG 封面")
    convert.add_argument("--controls", type=Path, help="工坊 WPK 的自定义 LuvPet 控制 JSON")
    convert.add_argument("--layers", type=Path, help="含 layers.json 和 assets/layers/ 的图层目录")
    workshop = sub.add_parser("workshop-base", help="把原生 ViewerEX LPK 与封面打包为 WPK")
    workshop.add_argument("source", type=Path)
    workshop.add_argument("output", type=Path)
    workshop.add_argument("--preview", type=Path, required=True)
    workshop.add_argument("--title")
    project = sub.add_parser("project-base", help="把 Cubism 源模型和封面制作成原生 WPK")
    project.add_argument("source", type=Path)
    project.add_argument("output", type=Path)
    project.add_argument("--preview", type=Path)
    project.add_argument("--title")
    project.add_argument("--native-wpk", action="store_true", help="从 Cubism 工程生成原生工坊底包")
    project.add_argument("--cover-source", choices=("camera", "file"), help="指定归档顺序，camera 为封面在前，file 为模型在前")
    project.add_argument("--author")
    project.add_argument("--description-file", type=Path, help="使用 UTF-8 工坊介绍文本")
    project.add_argument("--exstudio-recipe", type=Path, help="使用同一 EX Studio 导出的标识、名称和文件时间对照校验")
    strip = sub.add_parser("strip-control", help="从双应用包导出通用底包")
    strip.add_argument("source", type=Path)
    strip.add_argument("output", type=Path)
    args = parser.parse_args()
    if not args.command:
        from windows_app import launch
        launch()
        return
    try:
        destination = getattr(args, "output", None)
        if (args.command not in {"pack", "project-base"} and args.source.suffix.lower() not in {".wpk", ".lpk"}
                or destination is not None and destination.suffix.lower() not in {".wpk", ".lpk"}):
            raise ValueError("请选择 WPK 或 LPK")
        if args.command == "inspect":
            from viewer_formats import inspect_source
            print(json.dumps(inspect_source(args.source), ensure_ascii=False, indent=2))
            return
        if args.command == "convert":
            from viewer_formats import convert_package, load_layer_project
            layers = load_layer_project(args.layers) if args.layers else None
            catalog = convert_package(args.source, args.output, preview=args.preview, controls=args.controls, layers=layers)
            print(f"已转换 {args.output.resolve()}")
        elif args.command == "workshop-base":
            from viewer_formats import create_workshop_base
            print(f"已制作 {create_workshop_base(args.source, args.output, args.preview, args.title)}")
            return
        elif args.command == "project-base":
            from viewer_formats import create_workshop_project
            recipe = read_json(args.exstudio_recipe) if args.exstudio_recipe else None
            details = {}
            if args.author is not None:
                details["author"] = args.author
            if args.description_file:
                if args.description_file.stat().st_size > 32_000:
                    raise ValueError("工坊介绍文件过大")
                details["description"] = args.description_file.read_text(encoding="utf-8-sig")
            if args.cover_source:
                details["preview_first"] = args.cover_source == "camera"
            if recipe is not None and details:
                raise ValueError("对照导出请在对照文件里指定作者、介绍和封面顺序")
            export = create_workshop_project(args.source, args.output, args.preview, args.title,
                                             exstudio_recipe=recipe, native_workshop=args.native_wpk, workshop_details=details)
            print(f"已制作 {export}")
            return
        elif args.command == "pack":
            from viewer_formats import create_authored_package
            output = args.output or args.source.with_suffix(".wpk")
            print(f"已成包 {create_authored_package(args.source, output, args.preview)}")
            return
        elif args.command == "strip-control":
            from viewer_formats import strip_control
            print(f"已导出 {strip_control(args.source, args.output)}")
            return
        else:
            catalog = verify(args.source)
        print(describe_catalog(catalog))
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
