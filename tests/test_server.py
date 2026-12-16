"""Serveur local : jeton, Host, Origin, routes et fichiers statiques."""

import zmr_cockpit as zc
from tests.conftest import ADDR


def test_index_carries_token(client):
    status, body, headers = client.request("GET", "/", token=False)
    assert status == 200 and f'content="{client.token}"'.encode() in body
    assert "default-src 'self'" in headers["Content-Security-Policy"]


def test_api_requires_token(client):
    assert client.request("GET", "/api/state", token=False)[0] == 403
    assert client.request("GET", "/api/state", headers={"X-Cockpit-Token": "faux"})[0] == 403


def test_host_header_checked(client):
    status, _, _ = client.request("GET", "/api/state", headers={"Host": f"evil.example:{client.port}"})
    assert status == 403
    assert zc.host_header_ok("localhost:8075", 8075) and zc.host_header_ok("127.0.0.1:8075", 8075)
    assert not zc.host_header_ok("127.0.0.1:9999", 8075) and not zc.host_header_ok("[::1]:8075", 8075)


def test_cross_origin_write_refused(client):
    status, _, _ = client.request("PUT", "/api/config", {"worker": "x"}, headers={"Origin": "http://evil.example"})
    assert status == 403


def test_state_shape(client):
    status, s, _ = client.request("GET", "/api/state")
    assert status == 200
    assert s["version"] == zc.__version__ and s["threads"] == 4 and s["advice"]["threads"] == 4
    assert s["miner"]["running"] is False and s["miner"]["installed"] is False
    assert s["pool"]["official"] is True and s["pool"]["stats"]["reward"] == "12.5"
    assert s["pool"]["account"] is None   # pas d'adresse : compte non lu


def test_config_update_and_account(client, cockpit):
    status, out, _ = client.request("PUT", "/api/config", {"address": ADDR, "worker": "rig1", "threads": 3})
    assert status == 200 and out["config"]["threads"] == 3 and out["restart_needed"] is False
    assert (cockpit.data_dir / "config.json").exists()
    s = client.request("GET", "/api/state")[1]
    assert s["threads"] == 3 and s["pool"]["account"]["balance"] == "0.12345678"


def test_config_error_message(client):
    status, out, _ = client.request("PUT", "/api/config", {"address": "N1abc"})
    assert status == 400 and "transparente" in out["error"]


def test_start_without_address(client):
    status, out, _ = client.request("POST", "/api/miner/start", {})
    assert status == 400 and "adresse" in out["error"]


def test_start_without_miner(client):
    client.request("PUT", "/api/config", {"address": ADDR})
    status, out, _ = client.request("POST", "/api/miner/start", {})
    assert status == 400 and "introuvable" in out["error"]


def test_history_and_bad_period(client):
    status, d, _ = client.request("GET", "/api/history?period=1h")
    assert status == 200 and d["points"] == [] and 3600 <= d["range"][1] - d["range"][0] < 3660
    assert d["bucket"] == 60
    assert client.request("GET", "/api/history?period=2h")[0] == 400
    status, d, _ = client.request("GET", "/api/daily?days=60")
    assert status == 200 and d["rows"] == []


def test_pause_needs_running_miner(client):
    status, out, _ = client.request("POST", "/api/miner/pause", {})
    assert status == 409 and "arrêté" in out["error"]


def test_static_files(client):
    for name in ("cockpit.js", "cockpit.css", "apropos.js", "support.js", "vendor/qrcode.js", "icone.svg"):
        assert client.request("GET", f"/static/{name}", token=False)[0] == 200, name
    for bad in ("../zmr_cockpit.py", "vendor/LISEZMOI.md", "index.html", "%2e%2e/config.json"):
        assert client.request("GET", f"/static/{bad}", token=False)[0] == 404, bad


def test_wrong_content_type(client):
    status, _, _ = client.request("POST", "/api/miner/stop", None, headers={"Content-Type": "text/plain",
                                                                          "Content-Length": "2"})
    assert status == 415


def test_unknown_route(client):
    assert client.request("POST", "/api/nimporte", {})[0] == 404
    assert client.request("GET", "/api/nimporte")[0] == 404
