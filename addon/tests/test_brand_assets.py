"""The LocalPaw mark: one source, four copies that must not drift (docs/brand/README.md)."""
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SVG_COPIES = ["addon/petkit_local/web/static/logo.svg", "website/assets/logo.svg"]


def _png(path: Path):
    """(width, height, rows of RGBA bytes) for an 8-bit RGBA PNG, standard library only."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} is not a PNG"
    pos, idat, header = 8, b"", None
    while pos < len(data):
        size, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + size]
        pos += 12 + size
        if kind == b"IHDR":
            header = struct.unpack(">IIBB", body[:10])
        elif kind == b"IDAT":
            idat += body
    width, height, depth, colour = header
    assert (depth, colour) == (8, 6), f"{path.name}: expected 8-bit RGBA, got depth {depth} type {colour}"
    raw, stride, rows, prev = zlib.decompress(idat), width * 4, [], bytearray(width * 4)
    for y in range(height):
        kind = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - 4] if i >= 4 else 0
            b = prev[i]
            c = prev[i - 4] if i >= 4 else 0
            if kind == 1:
                line[i] = (line[i] + a) & 255
            elif kind == 2:
                line[i] = (line[i] + b) & 255
            elif kind == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    return width, height, rows


def _pixel(rows, x, y):
    return tuple(rows[y][x * 4:x * 4 + 4])


def test_the_svg_copies_are_the_one_source():
    source = (ROOT / "docs/brand/mark.svg").read_bytes()
    for rel in SVG_COPIES:
        assert (ROOT / rel).read_bytes() == source, f"{rel} differs from docs/brand/mark.svg"


def test_the_mark_has_no_text_and_uses_the_accent_blue():
    svg = (ROOT / "docs/brand/mark.svg").read_text()
    assert "<text" not in svg and "#03A9F4" in svg
    white = (ROOT / "docs/brand/mark-white.svg").read_text()
    assert "<mask" in white and "<text" not in white  # the paw is a real cut-out


def test_the_icons_have_their_size_and_transparent_corners():
    for rel, size in (("addon/icon.png", 256), ("addon/logo.png", 512)):
        width, height, rows = _png(ROOT / rel)
        assert (width, height) == (size, size), rel
        for x, y in ((1, 1), (width - 2, 1), (1, height - 2), (width - 2, height - 2)):
            assert _pixel(rows, x, y)[3] == 0, f"{rel}: corner ({x},{y}) is not transparent"
        # the house is the accent blue and the paw is white
        assert _pixel(rows, width // 5, height // 2) == (3, 169, 244, 255), rel
        assert _pixel(rows, int(width * .54), int(height * .62)) == (255, 255, 255, 255), rel
