"""Rebuild the PNGs emitted by the EX Studio transparent-edge filter."""
from io import BytesIO
import struct
import zlib

from PIL import Image
import numpy as np

_PADDING_LAYERS = 12
_IDAT_CHUNK_BYTES = 8192


def _pad_edges(pixels):
    height, width = pixels.shape[:2]
    filled = pixels[:, :, 3] != 0
    frontier = filled
    for _ in range(_PADDING_LAYERS):
        next_frontier = np.zeros_like(frontier)
        next_frontier[1:, :] |= frontier[:-1, :]
        next_frontier[:-1, :] |= frontier[1:, :]
        next_frontier[:, 1:] |= frontier[:, :-1]
        next_frontier[:, :-1] |= frontier[:, 1:]
        next_frontier &= ~filled

        rows, columns = np.nonzero(next_frontier)
        if not len(rows):
            break
        counts = np.zeros(len(rows), dtype=np.uint8)
        totals = np.zeros((len(rows), 3), dtype=np.uint16)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny = np.clip(rows + dy, 0, height - 1)
            nx = np.clip(columns + dx, 0, width - 1)
            # An out-of-bounds neighbor clamps to the current unfilled pixel.
            present = filled[ny, nx]
            counts[present] += 1
            totals[present] += pixels[ny[present], nx[present], :3]
        divisors = counts[:, None]
        pixels[rows, columns, :3] = (totals + (divisors - 1) // 2) // divisors
        filled = filled | next_frontier
        frontier = next_frontier


def _filtered_rows(pixels):
    height, width, channels = pixels.shape
    rows = pixels.reshape(height, width * channels)
    for start in range(0, height, 64):
        stop = min(start + 64, height)
        raw = rows[start:stop]
        left = np.zeros_like(raw)
        left[:, channels:] = raw[:, :-channels]
        above = np.empty_like(raw)
        above[0] = rows[start - 1] if start else 0
        above[1:] = raw[:-1]
        diagonal = np.zeros_like(raw)
        diagonal[:, channels:] = above[:, :-channels]

        left16, above16, diagonal16 = (array.astype(np.int16) for array in (left, above, diagonal))
        prediction = left16 + above16 - diagonal16
        a = np.abs(prediction - left16)
        b = np.abs(prediction - above16)
        c = np.abs(prediction - diagonal16)
        paeth = np.where((a <= b) & (a <= c), left, np.where(b <= c, above, diagonal))
        average = ((left16 + above16) // 2).astype(np.uint8)
        filters = (raw, raw - left, raw - above, raw - average, raw - paeth)
        scores = [np.abs(row.view(np.int8).astype(np.int16)).sum(axis=1) for row in filters]
        selected = np.argmin(scores, axis=0)
        encoded = np.empty((len(raw), raw.shape[1] + 1), dtype=np.uint8)
        encoded[:, 0] = selected
        for index, candidate in enumerate(filters):
            matching = selected == index
            encoded[matching, 1:] = candidate[matching]
        yield encoded.tobytes()


def _chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def padded_texture(source):
    with Image.open(source) as image:
        pixels = np.array(image.convert("RGBA"), dtype=np.uint8)
        width, height = image.size
    _pad_edges(pixels)
    # libpng leaves room for the DEFLATE lookahead, then advertises the
    # smaller window the decoder actually needs for a short image.
    data_size = height * (width * 4 + 1)
    window_bits = min(15, max(9, (data_size + 261).bit_length()))
    deflate = zlib.compressobj(level=1, wbits=window_bits)
    compressed = b"".join((*map(deflate.compress, _filtered_rows(pixels)), deflate.flush()))
    image_window_bits = max(8, (data_size - 1).bit_length())
    if image_window_bits < window_bits:
        method = ((image_window_bits - 8) << 4) | 8
        flags = compressed[1] & 0xE0
        flags += 31 - (((method << 8) | flags) % 31)
        compressed = bytes((method, flags)) + compressed[2:]

    output = BytesIO()
    output.write(b"\x89PNG\r\n\x1a\n")
    output.write(_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)))
    for offset in range(0, len(compressed), _IDAT_CHUNK_BYTES):
        output.write(_chunk(b"IDAT", compressed[offset:offset + _IDAT_CHUNK_BYTES]))
    output.write(_chunk(b"IEND", b""))
    return output.getvalue()
