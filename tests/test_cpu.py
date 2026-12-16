"""Détection du processeur et conseils d'optimisation."""

import zmr_cockpit as zc
from tests.conftest import FAKE_CPU


def write_cache(root, cpu, index, level, size, shared):
    d = root / f"cpu{cpu}" / "cache" / f"index{index}"
    d.mkdir(parents=True)
    (d / "level").write_text(f"{level}\n")
    (d / "size").write_text(f"{size}\n")
    (d / "shared_cpu_list").write_text(f"{shared}\n")


def test_linux_l3_sums_distinct_caches(tmp_path):
    # Ryzen à 2 CCX : deux L3 de 16 Mo, chacun partagé par 6 threads.
    for cpu in range(12):
        write_cache(tmp_path, cpu, 0, 1, "32K", str(cpu))
        write_cache(tmp_path, cpu, 3, 3, "16384K", "0-5" if cpu < 6 else "6-11")
    assert zc.linux_l3(tmp_path) == 32 * 1024 * 1024


def test_linux_l3_missing(tmp_path):
    assert zc.linux_l3(tmp_path) is None


def test_linux_cores_counts_physical_cores():
    info = "".join(f"processor\t: {i}\nphysical id\t: 0\ncore id\t\t: {i % 4}\n\n" for i in range(8))
    assert zc.linux_cores(info) == 4


def test_read_hugepages():
    meminfo = ("MemTotal:       16000000 kB\nHugePages_Total:    1280\nHugePages_Free:     100\n"
               "Hugepagesize:       2048 kB\n")
    assert zc.read_hugepages(meminfo) == {"total": 1280, "free": 100, "size_kb": 2048, "mem_mb": 15625}


def test_i5_1135g7_gets_4_threads_and_hugepages_command():
    a = zc.recommend(dict(FAKE_CPU))
    assert a["threads"] == 4
    assert "8 Mo" in a["why"]
    hp = [t for t in a["tips"] if t.get("command")]
    assert hp and hp[0]["command"].startswith("sudo sysctl -w vm.nr_hugepages=")
    assert int(hp[0]["command"].rsplit("=", 1)[1]) >= zc.HUGEPAGES_BASE + 4
    assert any("Plus de threads" in t["title"] for t in a["tips"])


def test_wsl_tips():
    cpu = {**FAKE_CPU, "wsl": True, "hugepages": {"total": 1280, "free": 1280, "size_kb": 2048, "mem_mb": 3900}}
    titles = [t["title"] for t in zc.recommend(cpu)["tips"]]
    assert "WSL : MSR impossible" in titles and "Mémoire WSL trop petite" in titles
    assert "Huge pages réservées" in titles


def test_windows_and_unknown_l3():
    cpu = {"model": "x", "cores": 6, "threads": 12, "l3": None, "platform": "win32"}
    a = zc.recommend(cpu)
    assert a["threads"] == 6 and "inconnu" in a["why"]
    assert any("administrateur" in t["text"] for t in a["tips"])


def test_threads_never_exceed_logical_cpus():
    cpu = {"model": "x", "cores": 2, "threads": 4, "l3": 64 * 1024 * 1024, "platform": "darwin"}
    assert zc.recommend(cpu)["threads"] == 4


def test_detect_cpu_runs_here():
    info = zc.detect_cpu()
    assert info["threads"] >= 1 and info["model"]
