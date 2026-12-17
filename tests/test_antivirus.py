"""Windows Defender : messages clairs quand le mineur est mis en quarantaine, exclusion limitée à son dossier."""

import base64
import subprocess

import pytest

import zmr_cockpit as zc
from tests.conftest import ADDR
from tests.test_install import release, tar_xz, zip_bytes


@pytest.fixture(autouse=True)
def x86(monkeypatch):
    monkeypatch.setattr(zc.pyplatform, "machine", lambda: "x86_64")


def _inner(cmd: list[str]) -> str:
    enc = cmd[-1].split("'-EncodedCommand','", 1)[1].split("'", 1)[0]
    return base64.b64decode(enc).decode("utf-16-le")


def test_command_targets_only_the_folder_and_asks_uac(tmp_path):
    folder = tmp_path / "Mes docs" / "l'ami" / "miner"
    cmd = zc.defender_exclusion_command(folder)
    assert cmd[0] == "powershell.exe" and "-Verb RunAs" in cmd[-1]
    inner = _inner(cmd)
    assert "Add-MpPreference -ExclusionPath " + zc._ps_quote(str(folder)) in inner
    assert "l''ami" in inner
    # jamais de désactivation globale
    for bad in ("DisableRealtimeMonitoring", "Set-MpPreference", "ExclusionProcess", "ExclusionExtension"):
        assert bad not in inner


def test_ps_quote_smart_apostrophes():
    assert zc._ps_quote("a\u2019b") == "'a\u2019\u2019b'"


class Run:
    def __init__(self, code=0, exc=None):
        self.code, self.exc, self.cmds = code, exc, []

    def __call__(self, cmd, **kw):
        self.cmds.append(cmd)
        if self.exc:
            raise self.exc
        return subprocess.CompletedProcess(cmd, self.code, b"", b"")


@pytest.mark.parametrize(("code", "match"), [(2, "refusée"), (3, "antivirus tiers")])
def test_exclusion_outcomes(tmp_path, code, match):
    assert "ajouté" in zc.add_defender_exclusion(tmp_path / "miner", "win32", run=Run(0))
    assert (tmp_path / "miner").is_dir()
    with pytest.raises(zc.MinerError, match=match):
        zc.add_defender_exclusion(tmp_path / "miner", "win32", run=Run(code))
    with pytest.raises(zc.MinerError, match="PowerShell"):
        zc.add_defender_exclusion(tmp_path / "miner", "win32", run=Run(exc=FileNotFoundError("powershell.exe")))


def test_exclusion_windows_only(tmp_path):
    run = Run(0)
    with pytest.raises(zc.MinerError, match="que Windows"):
        zc.add_defender_exclusion(tmp_path, "linux", run=run)
    assert run.cmds == []


def test_endpoint_refused_off_windows(client):
    status, out, _ = client.request("POST", "/api/miner/defender-exclusion", {})
    assert status == 400 and "Windows" in out["error"]


def test_quarantined_exe_explained(tmp_path, monkeypatch):
    """L'antivirus retire l'exe pendant l'extraction : message qui parle d'antivirus, pas d'archive vide."""
    archive = zip_bytes({"xmrig-zecnero/xmrig-zecnero.exe": b"MZ", "xmrig-zecnero/WinRing0x64.sys": b"x"})
    real = zc.extract_archive

    def quarantine(data, name, dest):
        real(data, name, dest)
        (dest / "xmrig-zecnero" / "xmrig-zecnero.exe").unlink()

    monkeypatch.setattr(zc, "extract_archive", quarantine)
    with pytest.raises(zc.MinerError, match="Defender"):
        zc.install_miner(tmp_path / "miner", "win32", opener=release("xmrig-zecnero-windows-x86_64.zip", archive))
    assert not (tmp_path / "miner" / zc.STAGING_DIR).exists()


def test_staging_inside_miner_dir_and_old_files_replaced(tmp_path):
    dest = tmp_path / "miner"
    (dest / "ancienne-version").mkdir(parents=True)
    (dest / "ancienne-version" / "xmrig-zecnero").write_bytes(b"old")
    archive = tar_xz({"xmrig-zecnero-linux-x86_64/xmrig-zecnero": b"new"})
    done = zc.install_miner(dest, "linux", opener=release("xmrig-zecnero-linux-x86_64.tar.xz", archive))
    assert sorted(p.name for p in dest.iterdir()) == ["xmrig-zecnero-linux-x86_64"]
    assert done["path"].startswith(str(dest)) and zc.find_miner(dest).read_bytes() == b"new"


def test_launch_blocked_by_antivirus(cockpit, tmp_path, monkeypatch):
    exe = tmp_path / "xmrig-zecnero.exe"
    exe.write_bytes(b"MZ")
    cockpit.update_config({"address": ADDR, "miner_path": str(exe)})

    def blocked(*a, **kw):
        e = OSError("Operation did not complete successfully because the file contains a virus")
        e.winerror = 225
        raise e

    monkeypatch.setattr(zc.subprocess, "Popen", blocked)
    status, out = cockpit.start_miner()
    assert status == 400 and "antivirus" in out["error"]


def test_state_flags_vanished_miner(cockpit):
    d = cockpit.miner.install_dir
    d.mkdir()
    (d / "WinRing0x64.sys").write_bytes(b"x")   # l'exe a été retiré, le reste est là
    m = cockpit.state()["miner"]
    assert m["vanished"] and not m["installed"] and m["install_dir"] == str(d)
    assert m["antivirus_doc"].endswith("docs/ANTIVIRUS.md")
