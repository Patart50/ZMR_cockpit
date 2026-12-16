"""Installation du mineur : empreinte SHA-256 vérifiée, archive extraite sans risque."""

import hashlib
import io
import os
import tarfile
import zipfile

import pytest

import zmr_cockpit as zc


def tar_xz(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as t:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def zip_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class Opener:
    def __init__(self, files: dict[str, bytes]):
        self.files = files
        self.urls: list[str] = []

    def open(self, req, timeout=None):
        url = req.full_url
        self.urls.append(url)
        name = url.rsplit("/", 1)[1]
        if name not in self.files:
            raise OSError("404")
        return Resp(self.files[name])


def release(asset: str, archive: bytes, sums_line: str | None = None) -> Opener:
    digest = hashlib.sha256(archive).hexdigest()
    sums = sums_line if sums_line is not None else f"{digest.upper()} *{asset}\r\n" + "0" * 64 + "  autre.tar.xz\r\n"
    return Opener({"SHA256SUMS": sums.encode(), asset: archive})


@pytest.fixture(autouse=True)
def x86(monkeypatch):
    monkeypatch.setattr(zc.pyplatform, "machine", lambda: "x86_64")


def test_linux_install(tmp_path):
    archive = tar_xz({"xmrig-zecnero-linux-x86_64/xmrig-zecnero": b"#!/bin/sh\n",
                      "xmrig-zecnero-linux-x86_64/LISEZ": b"x"})
    op = release("xmrig-zecnero-linux-x86_64.tar.xz", archive)
    done = zc.install_miner(tmp_path / "miner", "linux", opener=op)
    assert done["path"].endswith("xmrig-zecnero") and done["release"] == zc.MINER_RELEASE
    assert done["sha256"] == hashlib.sha256(archive).hexdigest()
    assert op.urls[0] == zc.DOWNLOAD_BASE + "SHA256SUMS"
    assert all(u.startswith("https://downloads.zecnero.org/") for u in op.urls)
    if os.name != "nt":   # pas de bit d'exécution sous Windows
        assert zc.find_miner(tmp_path / "miner").stat().st_mode & 0o111


def test_windows_zip(tmp_path):
    archive = zip_bytes({"xmrig-zecnero/xmrig-zecnero.exe": b"MZ", "xmrig-zecnero/WinRing0x64.sys": b"x"})
    done = zc.install_miner(tmp_path / "miner", "win32", opener=release("xmrig-zecnero-windows-x86_64.zip", archive))
    assert done["path"].endswith("xmrig-zecnero.exe")


def test_wrong_hash_rejected_and_nothing_installed(tmp_path):
    archive = tar_xz({"xmrig-zecnero": b"x"})
    sums = "ab" * 32 + "  xmrig-zecnero-linux-x86_64.tar.xz\n"
    op = release("xmrig-zecnero-linux-x86_64.tar.xz", archive, sums_line=sums)
    with pytest.raises(zc.MinerError, match="SHA-256 incorrecte"):
        zc.install_miner(tmp_path / "miner", "linux", opener=op)
    assert not (tmp_path / "miner").exists()


def test_asset_missing_from_sums(tmp_path):
    op = release("xmrig-zecnero-linux-x86_64.tar.xz", tar_xz({"x": b"x"}), sums_line="")
    with pytest.raises(zc.MinerError, match="absent de SHA256SUMS"):
        zc.install_miner(tmp_path / "miner", "linux", opener=op)


def test_path_traversal_refused(tmp_path):
    archive = tar_xz({"../../evil": b"x", "xmrig-zecnero": b"x"})
    with pytest.raises(zc.MinerError, match="suspect"):
        zc.install_miner(tmp_path / "miner", "linux", opener=release("xmrig-zecnero-linux-x86_64.tar.xz", archive))
    assert not (tmp_path / "evil").exists()


def test_archive_without_miner(tmp_path):
    archive = tar_xz({"README": b"x"})
    with pytest.raises(zc.MinerError, match="absent de l'archive"):
        zc.install_miner(tmp_path / "miner", "linux", opener=release("xmrig-zecnero-linux-x86_64.tar.xz", archive))


def test_unsupported(tmp_path, monkeypatch):
    with pytest.raises(zc.MinerError, match="Pas de mineur officiel"):
        zc.install_miner(tmp_path, "freebsd13")
    monkeypatch.setattr(zc.pyplatform, "machine", lambda: "aarch64")
    with pytest.raises(zc.MinerError, match="x86_64"):
        zc.install_miner(tmp_path, "linux")


def test_parse_sha256sums_formats():
    text = "AB" * 32 + " *a.zip\r\n" + "cd" * 32 + "  b c.tar.xz\nligne invalide\n"
    assert zc.parse_sha256sums(text) == {"a.zip": "ab" * 32, "b c.tar.xz": "cd" * 32}
