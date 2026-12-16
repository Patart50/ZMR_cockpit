"""Outils communs des tests : adresses fictives, faux processeur, faux mineur, serveur de test."""

from __future__ import annotations

import http.client
import json
import random
import sys
import threading
from pathlib import Path

import pytest

import zmr_cockpit as zc

HERE = Path(__file__).resolve().parent


def make_nu1(seed: int = 1, length: int = 98) -> str:
    """Adresse nu1… FICTIVE à somme de contrôle Bech32m valide (aucun portefeuille derrière)."""
    rnd = random.Random(seed)  # noqa: S311 — données de test, pas de secret
    data = [rnd.randrange(32) for _ in range(length)]
    hrp = "nu"
    h = [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]
    pm = zc._polymod(h + data + [0] * 6) ^ zc.BECH32M_CONST
    check = [(pm >> 5 * (5 - i)) & 31 for i in range(6)]
    return hrp + "1" + "".join(zc.BECH32[d] for d in data + check)


ADDR = make_nu1()

FAKE_CPU = {"model": "Intel(R) Core(TM) i5-1135G7 @ 2.40GHz", "cores": 4, "threads": 8, "l3": 8 * 1024 * 1024,
            "platform": "linux", "wsl": False, "machine": "x86_64",
            "hugepages": {"total": 0, "free": 0, "size_kb": 2048, "mem_mb": 15800}}

POOL_STATS = {
    "config": {"coin": "Zecnero", "symbol": "ZMR", "algorithm": "rx/zecnero2", "fee": 1, "payoutScheme": "PPLNS",
               "coinUnits": 100000000, "coinDifficultyTarget": 75, "minPaymentThreshold": 50000000, "maturity": 100},
    "pool": {"hashrate": 2500000, "miners": 420, "workers": 800, "totalBlocks": 1234,
             "lastBlockFound": "1797300000000"},
    "network": {"height": 60000, "difficulty": 300000000, "hashrate": 4000000, "reward": 1250000000},
    "warning": {"networkShare": 0.3037},
}


def pool_miner(worker: str = "rig1") -> dict:
    return {"miner": {"address": ADDR, "hashrate": 1800.5, "hashrate_1h": 1750.0, "balance": 12345678,
                      "immature": 2000000, "paid": 150000000, "in_flight": 0, "confirming": 0, "blocks_found": 0,
                      "workers": [{"name": worker, "hashrate": 1800.5, "hashrate_1h": 1750.0, "shares_1h": 40,
                                   "last_share": 1797300000}],
                      "payments": [{"time": 1797200000, "txid": "ab" * 32, "amount": 60000000, "fee": 10000,
                                    "status": "confirmed", "confirmations": 12}]},
            "connected": []}


class StubFetch:
    """Remplace l'accès à pool.zecnero.org."""

    def __init__(self, worker: str = "rig1"):
        self.calls: list[str] = []
        self.fail = False
        self.worker = worker

    def __call__(self, url: str):
        self.calls.append(url)
        if self.fail:
            raise zc.MinerError("HTTP 503")
        if url.endswith("/stats"):
            return json.loads(json.dumps(POOL_STATS))
        if "/miner/" in url:
            return pool_miner(self.worker)
        raise zc.MinerError("HTTP 404")


class FakeSystem:
    """Capteurs fixes : 80 % de CPU, 40 % de RAM, 62 °C."""

    def read(self) -> dict:
        return {"cpu": 80.0, "cores": [95.0, 90.0, 70.0, 65.0, 99.0, 88.0, 60.0, 73.0], "ram": 40.0,
                "ram_total_gb": 15.6, "temp": 62.0}


@pytest.fixture
def cockpit(tmp_path):
    c = zc.Cockpit(tmp_path, pool_api=zc.PoolApi(fetch=StubFetch()), cpu=dict(FAKE_CPU), system=FakeSystem())
    yield c
    c.miner.stop()


class Client:
    def __init__(self, port: int, token: str):
        self.port, self.token = port, token

    def request(self, method: str, path: str, body=None, token: bool = True, headers: dict | None = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        hdrs = {"Host": f"127.0.0.1:{self.port}"}
        if token:
            hdrs["X-Cockpit-Token"] = self.token
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            hdrs["Content-Type"] = "application/json"
        hdrs.update(headers or {})
        conn.request(method, path, body=data, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        ctype = resp.getheader("Content-Type") or ""
        out = json.loads(raw) if ctype.startswith("application/json") else raw
        return resp.status, out, dict(resp.getheaders())


@pytest.fixture
def client(cockpit):
    server = zc.make_server(cockpit, "127.0.0.1", 0)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield Client(server.server_address[1], cockpit.token)
    server.shutdown()
    server.server_close()


FAKE_XMRIG = HERE / "fake_xmrig.py"


@pytest.fixture
def fake_miner(tmp_path, monkeypatch):
    """Faux xmrig-zecnero (script Python) : sert /2/summary sur le port de la config."""
    if sys.platform == "win32":
        pytest.skip("faux mineur : script shell POSIX")
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    monkeypatch.setattr(zc, "XMRIG_API_PORT", port)
    wrapper = tmp_path / "bin" / "xmrig-zecnero"
    wrapper.parent.mkdir()
    wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{FAKE_XMRIG}" "$@"\n')
    wrapper.chmod(0o755)
    return wrapper
