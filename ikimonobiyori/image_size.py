"""画像のバイト列の先頭(ヘッダー)から、幅と高さを読む(2026-12-11。標準ライブラリだけ。画像は開かない・変えない)。

JPEG(SOF の印)・PNG(IHDR)・WebP(VP8 / VP8L / VP8X)。読めなければ None(呼び出し側は今までどおりに扱う)。
JPEG の向き(EXIF Orientation)は見ない(縦の写真を横と読むことがある。そのときは今までどおり切り取って見せる)。"""
import struct

_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def size(data):
    """→ (幅, 高さ) か None。"""
    b = bytes(data or b"")
    try:
        if b[:8] == b"\x89PNG\r\n\x1a\n" and b[12:16] == b"IHDR":
            return _ok(struct.unpack(">II", b[16:24]))
        if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
            c = b[12:16]
            if c == b"VP8X":
                return _ok((int.from_bytes(b[24:27], "little") + 1, int.from_bytes(b[27:30], "little") + 1))
            if c == b"VP8 ":
                w, h = struct.unpack("<HH", b[26:30])
                return _ok((w & 0x3FFF, h & 0x3FFF))
            if c == b"VP8L":
                v = int.from_bytes(b[21:25], "little")
                return _ok(((v & 0x3FFF) + 1, ((v >> 14) & 0x3FFF) + 1))
            return None
        if b[:2] == b"\xff\xd8":
            i = 2
            while i + 9 <= len(b):
                if b[i] != 0xFF:
                    i += 1
                    continue
                m = b[i + 1]
                if m == 0xFF:
                    i += 1
                    continue
                if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
                    i += 2
                    continue
                if m in _SOF:
                    h, w = struct.unpack(">HH", b[i + 5:i + 9])
                    return _ok((w, h))
                if m in (0xD9, 0xDA):
                    return None
                i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    except struct.error:
        return None
    return None


def _ok(wh):
    w, h = int(wh[0]), int(wh[1])
    return (w, h) if w > 0 and h > 0 else None


def is_landscape(wh, min_ratio):
    """幅 / 高さ が min_ratio 以上なら真。大きさが分からなければ None。"""
    if not wh:
        return None
    return wh[0] / wh[1] >= min_ratio
