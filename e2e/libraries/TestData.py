"""Small helpers for the suite: Kyiv dates, unique e-mails, EAN-13 barcode images, reading downloaded JSON."""
import json
import struct
import uuid
import zlib
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from robot.api.deco import keyword, library

L = (
    "0001101", "0011001", "0010011", "0111101", "0100011", "0110001", "0101111", "0111011", "0110111", "0001011",
)
G = (
    "0100111", "0110011", "0011011", "0100001", "0011101", "0111001", "0000101", "0010001", "0001001", "0010111",
)
R = (
    "1110010", "1100110", "1101100", "1000010", "1011100", "1001110", "1010000", "1000100", "1001000", "1110100",
)
PARITY = (
    "LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG", "LGGLLG", "LGGGLL", "LGLGLG", "LGLGGL", "LGGLGL",
)


def _png(width: int, height: int, rows: list[bytes]) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + r for r in rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


@library(scope="GLOBAL", auto_keywords=False)
class TestData:
    @keyword
    def kyiv_today(self, offset_days: int = 0) -> str:
        """Today in Europe/Kyiv (the app's "today"), plus an optional offset, as YYYY-MM-DD."""
        d = datetime.now(ZoneInfo("Europe/Kyiv")).date() + timedelta(days=int(offset_days))
        return d.isoformat()

    @keyword
    def shift_date(self, iso: str, days: int) -> str:
        return (date.fromisoformat(iso) + timedelta(days=int(days))).isoformat()

    @keyword
    def unique_email(self, prefix: str = "e2e") -> str:
        return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"

    @keyword
    def ean13(self, prefix: str = "482") -> str:
        """A valid EAN-13 starting with `prefix` (unique digits for the rest)."""
        body = (prefix + str(uuid.uuid4().int)[: 12 - len(prefix)])[:12]
        total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(body))
        return body + str((10 - total % 10) % 10)

    @keyword
    def create_barcode_image(self, code: str, path: str, module: int = 4, height: int = 150) -> str:
        """Writes a PNG with an EAN-13 barcode (quiet zones included) that the app's scanner can decode."""
        if len(code) != 13 or not code.isdigit():
            raise ValueError("EAN-13 needs 13 digits")
        parity = PARITY[int(code[0])]
        bits = "101"
        for i, ch in enumerate(code[1:7]):
            bits += (L if parity[i] == "L" else G)[int(ch)]
        bits += "01010"
        for ch in code[7:]:
            bits += R[int(ch)]
        bits += "101"
        quiet = "0" * 12
        line = quiet + bits + quiet
        row = b"".join((b"\x00" if b == "1" else b"\xff") * int(module) for b in line)
        margin = [b"\xff" * len(row)] * 20
        img = _png(len(row), height + 40, margin + [row] * height + margin)
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(img)
        return str(out)

    @keyword
    def read_json_file(self, path: str) -> dict:
        return json.loads(Path(path).read_text(encoding="utf-8"))

    @keyword
    def get_top_level_keys(self, data: dict) -> list:
        return list(data.keys())
