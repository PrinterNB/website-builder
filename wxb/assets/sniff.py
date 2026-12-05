"""Header-only image dimension sniffing (plan 10.1/14.3).

Stdlib cannot DECODE jpeg/gif/webp pixels, but it can read the intrinsic
dimensions straight out of the headers -- ~80 lines, no decoding. Feeds
width/height on <img> so the exported site has no layout shift. PNG also
validates; SVG is text (dimensions come from its viewBox when present).
"""

import struct

PNG_SIG = b"\x89PNG\r\n\x1a\n"


def sniff_image(data):
    """Magic bytes: JPEG FFD8 | PNG 89504E47 | GIF 'GIF8' | RIFF+WEBP@8:12 | SVG text."""
    if len(data) >= 2 and data[:2] == b"\xff\xd8":
        return True
    if len(data) >= 4 and data[:4] == b"\x89PNG":
        return True
    if len(data) >= 4 and data[:4] == b"GIF8":
        return True
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    if _is_svg(data):
        return True
    return False


def _is_svg(data):
    head = data[:200].lstrip()
    if not head:
        return False
    # allow a UTF-8 BOM / whitespace then '<svg' or an XML prolog before it
    if head[:3] == b"\xef\xbb\xbf":
        head = head[3:].lstrip()
    if head[:4] == b"<svg":
        return True
    if head[:5] == b"<?xml":
        low = data[:2000].lower()
        return b"<svg" in low
    return False


def read_image_size(data):
    """(width, height) or None. Header-only; never raises on short/garbage input."""
    try:
        if data[:8] == PNG_SIG and len(data) >= 24:
            w, h = struct.unpack(">II", data[16:24])
            return (w, h)
        if data[:4] == b"GIF8" and len(data) >= 10:
            w, h = struct.unpack("<HH", data[6:10])
            return (w, h)
        if data[:2] == b"\xff\xd8":
            return _jpeg_size(data)
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
            return _webp_size(data)
        if _is_svg(data):
            return _svg_size(data)
    except Exception:
        return None
    return None


def _jpeg_size(data):
    # scan SOF markers (exclude DHT/JPG/etc.), read h/w big-endian
    i = 2
    n = len(data)
    while i + 9 < n:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        seglen = struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                      0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return (w, h)
        i += 2 + seglen
    return None


def _webp_size(data):
    fourcc = data[12:16]
    if fourcc == b"VP8 ":  # lossy: frame header at offset 26ish
        if len(data) >= 30 and data[23] == 0x9D and data[24] == 0x01 and data[25] == 0x2A:
            w = struct.unpack("<H", data[26:28])[0] & 0x3FFF
            h = struct.unpack("<H", data[28:30])[0] & 0x3FFF
            return (w, h)
        return None
    if fourcc == b"VP8L":  # lossless
        if len(data) >= 25 and data[20] == 0x2F:
            bits = struct.unpack("<I", data[21:25])[0]
            return ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
        return None
    if fourcc == b"VP8X":  # extended: canvas size at offset 24 (24-bit little endian)
        if len(data) >= 30:
            w = 1 + (data[24] | (data[25] << 8) | (data[26] << 16))
            h = 1 + (data[27] | (data[28] << 8) | (data[29] << 16))
            return (w, h)
    return None


def _svg_size(data):
    import re
    m = re.search(rb'<svg[^>]*\bwidth="(\d+(?:\.\d+)?)"[^>]*\bheight="(\d+(?:\.\d+)?)"',
                  data[:4000])
    if m:
        return (int(float(m.group(1))), int(float(m.group(2))))
    m = re.search(rb'viewBox="[\d.\s]+[-\d.]+\s+[-\d.]+\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)',
                  data[:4000])
    if m:
        return (int(float(m.group(1))), int(float(m.group(2))))
    return None