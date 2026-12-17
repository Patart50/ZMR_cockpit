"""Configuration générée pour xmrig-zecnero et lecture de son API."""

import zmr_cockpit as zc
from tests.conftest import ADDR


def make(tmp_path, wsl=False, **extra):
    cfg = zc.validate_config({"address": ADDR, "worker": "rig1", **extra})
    return zc.xmrig_config(cfg, 4, tmp_path / "miner.log", "jeton", wsl)


def test_official_pool_entry(tmp_path):
    doc = make(tmp_path)
    p = doc["pools"][0]
    assert p["url"] == "stratum.zecnero.org:3334" and p["tls"] is True
    assert p["tls-fingerprint"] == zc.OFFICIAL_FINGERPRINT
    assert p["algo"] == "rx/zecnero2" and p["user"] == f"{ADDR}.rig1"
    assert doc["cpu"]["rx"] == [-1, -1, -1, -1] and doc["cpu"]["huge-pages"] is True
    assert doc["http"] == {"enabled": True, "host": "127.0.0.1", "port": zc.XMRIG_API_PORT,
                           "access-token": "jeton", "restricted": False}
    assert doc["randomx"]["wrmsr"] is True and doc["donate-level"] == 0


def test_wsl_disables_msr(tmp_path):
    assert make(tmp_path, wsl=True)["randomx"]["wrmsr"] is False


def test_backup_pools_order_and_disabled_skipped(tmp_path):
    pools = [zc.official_pool(), {"name": "Secours", "host": "backup.example", "port": 3333, "tls": False},
             {"name": "Off", "host": "off.example", "port": 1, "enabled": False}]
    doc = make(tmp_path, pools=pools)
    assert [p["url"] for p in doc["pools"]] == ["stratum.zecnero.org:3334", "backup.example:3333"]
    assert "tls-fingerprint" not in doc["pools"][1]


def test_parse_summary():
    s = zc.parse_summary({"hashrate": {"total": [1000.0, None, 900.5], "highest": 1200},
                          "results": {"diff_current": 5000, "shares_good": 3, "best": [10, "x"]},
                          "connection": {"pool": "stratum.zecnero.org:3334", "accepted": 3, "rejected": 1,
                                         "tls": "TLSv1.3"},
                          "hugepages": [584, 1168], "uptime": 60, "cpu": {"msr": "intel", "threads": [[0], [1]]}})
    assert s["hr10s"] == 1000.0 and s["hr60s"] is None and s["hr15m"] == 900.5
    assert s["hugepages_pct"] == 50 and s["accepted"] == 3 and s["rejected"] == 1
    assert s["best"] == [10] and s["threads"] == 2 and s["msr"] == "intel"
    assert zc.parse_summary(None) is None


def test_parse_summary_real_xmrig_cpu_block():
    """XMRig 6 : cpu.threads est un entier (threads logiques). Avant 1.2.1 : « object of type 'int' has no len() »."""
    s = zc.parse_summary({"hashrate": {"total": [2100.5, 2050.0, None], "highest": 2200.0},
                          "cpu": {"brand": "AMD Ryzen 5 5600X", "cores": 6, "threads": 12, "msr": "ryzen_19h"},
                          "hugepages": [1174, 1174], "results": {"best": 12345}, "connection": "x"})
    assert s["threads"] is None and s["hr10s"] == 2100.5 and s["msr"] == "ryzen_19h"
    assert s["best"] == [] and s["accepted"] == 0 and s["hugepages_pct"] == 100
