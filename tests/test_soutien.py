"""Auteur et soutien : adresses valides, identiques à commun-crypto, QR code local."""

import hashlib
import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SUPPORT_JS = ROOT / "static" / "support.js"
QR_LIB = ROOT / "static" / "vendor" / "qrcode.js"
QR_SHA256 = "18ae399f81182bc9de916e9c77b195df20cc58d6f2d55a62b085a299f1bf1780"   # qrcode-generator 1.5.2
BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def bech32_v0_ok(addr: str) -> bool:
    sep = addr.rfind("1")
    hrp, data = addr[:sep], [BECH32.find(c) for c in addr[sep + 1:]]
    if hrp != "bc" or -1 in data:
        return False
    gen = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
    chk = 1
    for v in [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp] + data:
        top = chk >> 25
        chk = ((chk & 0x1FFFFFF) << 5) ^ v
        for i in range(5):
            if (top >> i) & 1:
                chk ^= gen[i]
    return chk == 1


def literals(text: str) -> list[str]:
    return re.findall(r"'((?:[^'\\]|\\.)*)'", text)


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)^\s*//.*$", "", text)


def support_block(text: str) -> str:
    text = strip_comments(text)
    start = text.index("export const AUTHOR")
    end = text.find("const BECH32")
    return text[start:end if end > 0 else len(text)]


def test_addresses_are_valid():
    text = SUPPORT_JS.read_text(encoding="utf-8")
    btc = re.search(r"address: '(bc1[^']+)'", text).group(1)
    evm = re.search(r"address: '(0x[^']+)'", text).group(1)
    assert bech32_v0_ok(btc)
    assert re.fullmatch(r"0x[0-9a-fA-F]{40}", evm)
    assert f"qr: '{btc}'" in text and f"qr: '{evm}'" in text and "bitcoin:" not in text


def test_author():
    text = SUPPORT_JS.read_text(encoding="utf-8")
    assert "name: 'Arnaud'" in text and "handle: 'Patart50'" in text


@pytest.mark.skipif(not os.environ.get("COMMUN_SUPPORT_TS"), reason="COMMUN_SUPPORT_TS non défini (CI)")
def test_same_as_commun_crypto():
    ts = Path(os.environ["COMMUN_SUPPORT_TS"]).read_text(encoding="utf-8")
    js = SUPPORT_JS.read_text(encoding="utf-8")
    assert literals(support_block(js)) == literals(support_block(ts))


def test_qr_library_unchanged():
    assert hashlib.sha256(QR_LIB.read_bytes()).hexdigest() == QR_SHA256
