"""LovePet-specific image layers shared by the editor and workshop packager."""

from io import BytesIO
from pathlib import Path
import re


LAYER_DIRECTORY = "assets/layers/"
OVERRIDE_DIRECTORY = "assets/overrides/"
MAX_OVERRIDE_BYTES = 64 * 1024 * 1024
MAX_OVERRIDE_TOTAL = 256 * 1024 * 1024
MAX_LAYERS = 24
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_LAYER_BYTES = 32 * 1024 * 1024
MAX_LAYER_PIXELS = 24_000_000
LAYER_ID = re.compile(r"[a-zA-Z0-9_-]{1,64}")
LAYER_ASSET = re.compile(r"assets/layers/[a-zA-Z0-9_-]{1,64}\.(?:png|jpe?g|webp)")
OVERRIDE_ASSET = re.compile(r"assets/overrides/[a-zA-Z0-9_-]{1,64}\.(?:png|jpe?g|webp|json|mtn|moc3?|wav|mp3|m4a|ogg|flac)")
RANGES = {"x": (-2, 3), "y": (-2, 3), "width": (.01, 3), "rotation": (-180, 180), "opacity": (0, 1)}


def validate_layers(layers):
    if not isinstance(layers, list) or len(layers) > MAX_LAYERS:
        raise ValueError(f"图层配置无效，最多 {MAX_LAYERS} 层")
    ids, assets = set(), set()
    for layer in layers:
        if not isinstance(layer, dict) or set(layer) != {"id", "name", "asset", "plane", "visible", *RANGES}:
            raise ValueError("图层字段不完整或包含未知字段")
        identifier, name, asset = layer["id"], layer["name"], layer["asset"]
        if (not isinstance(identifier, str) or not LAYER_ID.fullmatch(identifier) or identifier in ids
                or not isinstance(name, str) or not name.strip() or len(name) > 128
                or not isinstance(asset, str) or not LAYER_ASSET.fullmatch(asset)
                or layer["plane"] not in ("behind", "front") or type(layer["visible"]) is not bool):
            raise ValueError("图层编号、名称、图片或叠放方式无效")
        for key, (low, high) in RANGES.items():
            value = layer[key]
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError(f"图层「{name}」的 {key} 超出范围")
        ids.add(identifier)
        assets.add(asset)
    return ids, assets


def override_paths(overrides, files):
    if not isinstance(overrides, dict) or len(overrides) > 32:
        raise ValueError("最多可替换 32 个底包素材")
    assets = set()
    for member, asset in overrides.items():
        if (member not in files or Path(member).name.lower() in {"config.mlve", "1d862f7d02e6008f4550188a31ca654f"}
                or not isinstance(asset, str) or not OVERRIDE_ASSET.fullmatch(asset) or asset in assets):
            raise ValueError(f"素材替换映射无效：{member}")
        assets.add(asset)
    return assets


def image_header(data, suffix):
    if suffix == "png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if suffix in {"jpg", "jpeg"}:
        return data.startswith(b"\xff\xd8\xff")
    return suffix == "webp" and data.startswith(b"RIFF") and data[8:12] == b"WEBP"


def read_layer_image(path):
    path = Path(path)
    if not 0 < path.stat().st_size <= MAX_IMAGE_BYTES:
        raise ValueError("单张图层图片不能超过 8 MiB")
    data = path.read_bytes()
    if not image_header(data, path.suffix[1:].lower()):
        raise ValueError("请选择有效的 PNG、JPG 或 WebP 图片")
    return data


def validate_layer_image(data, suffix):
    from PIL import Image

    if not 0 < len(data) <= MAX_IMAGE_BYTES or not image_header(data, suffix):
        raise ValueError("请选择有效的 PNG、JPG 或 WebP 图片")
    try:
        with Image.open(BytesIO(data)) as image:
            if not 1 <= image.width <= 4096 or not 1 <= image.height <= 4096 or getattr(image, "is_animated", False):
                raise ValueError("请选择边长不超过 4096 像素的静态图片")
            image.verify()
            return image.width * image.height
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError("图层图片无法解码") from error
