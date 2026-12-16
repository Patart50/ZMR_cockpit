"""Configuration : valeurs par défaut, validation, pools, enregistrement."""

import json

import pytest

import zmr_cockpit as zc
from tests.conftest import ADDR


def test_defaults_use_official_tls_pool():
    cfg = zc.empty_config()
    p, backup = cfg["pools"]
    assert (p["host"], p["port"], p["tls"]) == ("stratum.zecnero.org", 3334, True)
    assert p["fingerprint"] == zc.OFFICIAL_FINGERPRINT
    assert (backup["host"], backup["port"], backup["tls"], backup["fingerprint"]) == ("stratum.zecnero.org", 3333,
                                                                                      False, "")
    assert cfg["threads"] == 0 and cfg["huge_pages"] is True
    assert zc.RE_WORKER.match(cfg["worker"])


def test_full_validation():
    cfg = zc.validate_config({"address": ADDR, "worker": "salon-pc", "threads": 4, "priority": 2,
                              "kwh_price": "0,2016", "tdp_watts": "28", "fixed_watts": 15,
                              "price_eur": "0.35"})
    assert cfg["address"] == ADDR and cfg["worker"] == "salon-pc"
    assert cfg["kwh_price"] == "0.2016" and cfg["price_eur"] == "0.35"
    assert cfg["tdp_watts"] == 28 and cfg["fixed_watts"] == 15


@pytest.mark.parametrize("data,needle", [
    ({"worker": "mauvais nom!"}, "worker"),
    ({"threads": -1}, "Threads"),
    ({"priority": 9}, "Priorité"),
    ({"kwh_price": "abc"}, "kWh"),
    ({"tdp_watts": 99999}, "1000"),
    ({"fixed_watts": -1}, "2000"),
    ({"pools": []}, "Au moins une pool"),
    ({"pools": [{"host": "pool.example", "port": 0}]}, "port"),
    ({"pools": [{"host": "bad host", "port": 3333}]}, "Hôte"),
    ({"pools": [{"host": "pool.example", "port": 3333, "tls": False, "fingerprint": "ab" * 32}]}, "TLS"),
    ({"pools": [{"host": "pool.example", "port": 3333, "fingerprint": "xyz", "tls": True}]}, "empreinte"),
    ({"pools": [{"host": "pool.example", "port": 3333, "enabled": False}]}, "Activez"),
    ({"pools": [{"host": "p.example", "port": 1}] * 6}, "maximum"),
    ({"miner_path": "/nulle/part/xmrig"}, "introuvable"),
])
def test_refusals(data, needle):
    with pytest.raises(zc.ConfigError, match=needle):
        zc.validate_config(data)


def test_pool_host_prefix_and_fingerprint_colons():
    p = zc.validate_pool({"host": "stratum+ssl://Pool.Example.org", "port": "4444", "tls": True,
                          "fingerprint": ":".join(["AB"] * 32)})
    assert p["host"] == "pool.example.org" and p["port"] == 4444 and p["fingerprint"] == "ab" * 32


def test_stratum_user():
    pool = zc.official_pool()
    assert zc.stratum_user(pool, ADDR, "rig1") == f"{ADDR}.rig1"
    assert zc.stratum_user(pool, ADDR, "") == ADDR
    assert zc.stratum_user({**pool, "user": "compte.perso"}, ADDR, "rig1") == "compte.perso"


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    cfg = zc.validate_config({"address": ADDR, "threads": 3})
    zc.save_config(path, cfg)
    assert zc.load_config(path) == cfg
    assert not (tmp_path / "config.json.tmp").exists()


def test_load_broken_config(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{pas du json", encoding="utf-8")
    with pytest.raises(zc.ConfigError, match="illisible"):
        zc.load_config(path)
    path.write_text(json.dumps({"address": "N1xyz"}), encoding="utf-8")
    with pytest.raises(zc.ConfigError, match="transparente"):
        zc.load_config(path)
