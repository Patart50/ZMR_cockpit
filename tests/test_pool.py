"""Pool officielle : lecture des statistiques et du compte, cache de 60 s, estimation des gains."""

from decimal import Decimal

import zmr_cockpit as zc
from tests.conftest import ADDR, POOL_STATS, StubFetch, pool_miner


def test_parse_stats():
    s = zc.parse_pool_stats(POOL_STATS)
    assert s["reward"] == "12.5" and s["min_payment"] == "0.5" and s["block_time"] == 75
    assert s["net_hashrate"] == 4_000_000 and s["height"] == 60000 and s["fee"] == 1
    assert s["last_block"] == 1797300000 and s["pool_share"] == 0.3037


def test_parse_miner_amounts_in_zatoshis():
    m = zc.parse_pool_miner(pool_miner("salon"))
    assert m["balance"] == "0.12345678" and m["paid"] == "1.5" and m["immature"] == "0.02"
    assert m["workers"][0]["name"] == "salon" and m["payments"][0]["amount"] == "0.6"


def test_cache_respects_one_minute():
    fetch = StubFetch()
    api = zc.PoolApi(fetch=fetch)
    api.stats(now=1000)
    api.stats(now=1059)
    assert len(fetch.calls) == 1
    api.stats(now=1061)
    assert len(fetch.calls) == 2


def test_error_keeps_last_value_and_is_reported():
    fetch = StubFetch()
    api = zc.PoolApi(fetch=fetch)
    first, err, _ = api.miner(ADDR, now=0)
    assert first and err is None
    fetch.fail = True
    again, err, _ = api.miner(ADDR, now=100)
    assert again == first and err == "HTTP 503"
    assert fetch.calls[-1] == f"{zc.POOL_API}/miner/{ADDR}"


def test_economics():
    stats = zc.parse_pool_stats(POOL_STATS)
    cfg = {**zc.empty_config(), "kwh_price": "0.20", "price_eur": "0.50"}
    e = zc.economics(4000.0, stats, cfg, 28)
    # 4 kH/s sur 4 MH/s = 0,1 % ; 1152 blocs/jour × 12,5 ZMR × 0,99 × 0,97 × 0,001
    expected = Decimal("0.001") * 1152 * Decimal("12.5") * Decimal("0.99") * Decimal("0.97")
    assert Decimal(e["zmr_day"]) == expected.quantize(Decimal("0.00000001"))
    assert e["kwh_day"] == "0.67" and e["power_eur_day"] == "0.1344"
    assert Decimal(e["net_eur_day"]) == (Decimal(e["eur_day"]) - Decimal("0.1344")).quantize(Decimal("0.0001"))


def test_economics_without_data():
    e = zc.economics(None, None, zc.empty_config())
    assert e["zmr_day"] is None and e["power_eur_day"] is None


def test_real_stats_response():
    """Extrait d'une vraie réponse de pool.zecnero.org/api/stats (16/12/2026)."""
    import json
    from pathlib import Path

    raw = json.loads((Path(__file__).parent / "pool_stats_2026-12-16.json").read_text(encoding="utf-8"))
    s = zc.parse_pool_stats(raw)
    assert s["algorithm"] == zc.ALGO and s["block_time"] == 75 and s["min_payment"] == "0.5"
    assert s["net_hashrate"] > 0 and Decimal(s["reward"]) > 0 and 0 < s["pool_share"] < 1
    ports = {p["port"]: p["tls"] for p in raw["config"]["ports"]}
    assert ports == {zc.OFFICIAL_PORT_TLS: True, zc.OFFICIAL_PORT: False}
    assert raw["config"]["stratumTls"] == f"{zc.OFFICIAL_HOST}:{zc.OFFICIAL_PORT_TLS}"
