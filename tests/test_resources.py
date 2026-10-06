import struct

from notion_feed_reader.resources import ICON_ICO, ICON_PNG


def test_icon_files_present_and_valid():
    assert ICON_PNG.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    data = ICON_ICO.read_bytes()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind) == (0, 1) and count >= 6
    sizes = []
    for i in range(count):
        w, h, _, _, _, _, length, offset = struct.unpack("<BBBBHHII", data[6 + 16 * i: 22 + 16 * i])
        sizes.append(w or 256)
        assert data[offset:offset + 8] == b"\x89PNG\r\n\x1a\n" and offset + length <= len(data)
    assert {16, 32, 48, 256} <= set(sizes)
