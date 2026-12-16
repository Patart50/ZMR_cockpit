"""Lancement réel d'un faux xmrig-zecnero : démarrage, lecture de l'API, historique, arrêt."""

import time

import zmr_cockpit as zc
from tests.conftest import ADDR


def setup(cockpit, wrapper, **extra):
    status, out = cockpit.update_config({"address": ADDR, "worker": "rig1", "miner_path": str(wrapper), **extra})
    assert status == 200, out


def test_start_sample_stop(cockpit, fake_miner):
    setup(cockpit, fake_miner)
    status, out = cockpit.start_miner()
    assert status == 200, out
    assert "4 threads" in out["message"] and cockpit.miner.running()
    assert cockpit.start_miner()[0] == 400   # déjà lancé
    live = None
    for _ in range(40):
        cockpit.sample(now=time.time())
        live = cockpit.live
        if live:
            break
        time.sleep(0.1)
    assert live and live["hr60s"] == 1801.2 and live["hugepages_pct"] == 100 and live["algo"] == "rx/zecnero2"
    cockpit.state()                              # charge les statistiques de la pool (cache)
    cockpit.sample(now=time.time() + 5)          # 5 s de minage comptées
    pts = cockpit.history.series("1h", cockpit.config)["points"]
    assert pts and pts[-1]["hs"] == 1820.5 and pts[-1]["temp"] == 62.0 and pts[-1]["coins"] > 0
    s = cockpit.state()
    assert s["miner"]["running"] and s["economics"]["zmr_day"]
    assert s["system"]["cpu"] == 80.0 and s["system"]["watts"] == 52.0 and s["system"]["max_watts"] == 65.0
    assert s["gains"]["today"]["hours"] > 0 and s["gains"]["hashrate"]["peak_24h"] == 1820.5
    assert cockpit.pause_miner()[0] == 200
    cockpit.sample(now=time.time() + 10)
    assert cockpit.live["paused"] is True
    assert cockpit.pause_miner(resume=True)[0] == 200
    assert "use pool stratum.zecnero.org:3334" in "\n".join(cockpit.log()["lines"])
    assert cockpit.stop_miner()[1]["message"] == "Mineur arrêté."
    assert not cockpit.miner.running()


def test_restart_from_pid_file(cockpit, fake_miner, tmp_path):
    """Cockpit relancé alors que le mineur tourne : il le retrouve par miner.pid et sait l'arrêter."""
    setup(cockpit, fake_miner)
    assert cockpit.start_miner()[0] == 200
    other = zc.Cockpit(cockpit.data_dir, pool_api=cockpit.pool, cpu=cockpit.cpu)
    assert other.miner.running()
    assert other.stop_miner()[1]["message"] == "Mineur arrêté."
    for _ in range(20):
        if not cockpit.miner.running():
            break
        time.sleep(0.1)
    assert not cockpit.miner.running()


def test_crash_at_start_is_explained(cockpit, fake_miner):
    pool = {**zc.official_pool(), "password": "FAKE_CRASH"}
    setup(cockpit, fake_miner, pools=[pool])
    status, out = cockpit.start_miner()
    assert status == 400
    assert "arrêté au démarrage (code 2)" in out["error"] and "unsupported algorithm" in out["error"]
    assert not cockpit.miner.running()


def test_optimize_applies_threads(cockpit, fake_miner):
    setup(cockpit, fake_miner)
    status, out = cockpit.apply_threads({"threads": 3})
    assert status == 200 and cockpit.threads() == 3
    assert cockpit.start_miner()[0] == 200
    status, out = cockpit.apply_threads({"threads": 2})
    assert status == 200 and "2 threads" in out["message"]
    assert cockpit.miner.running()
