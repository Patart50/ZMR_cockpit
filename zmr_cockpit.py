#!/usr/bin/env python3
"""zmr-cockpit : minage Zecnero (ZMR) sur processeur, depuis une page locale.

Un seul fichier, bibliothèque standard uniquement. Le cockpit pilote le mineur
officiel xmrig-zecnero vers la pool officielle (ou vos pools), sans installer
de nœud. Il écoute sur cette machine seulement et ne parle qu'à :
  - pool.zecnero.org (statistiques de la pool et de votre compte, au plus 1 fois par minute) ;
  - downloads.zecnero.org (téléchargement du mineur, seulement quand vous le demandez) ;
  - l'API locale du mineur (127.0.0.1).

Licence AGPL-3.0. Créé par Arnaud (Patart50) : https://github.com/Patart50
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import http.server
import io
import ipaddress
import json
import os
import platform as pyplatform
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

__version__ = "1.2.1"

# ======================== CONSTANTES ========================
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8075
MIN_PYTHON = (3, 10)
APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
CONFIG_NAME = "config.json"
DB_NAME = "zmr-cockpit.db"
MAX_BODY = 64 * 1024
MAX_DRAIN = 1024 * 1024
SAMPLE_S = 5.0                 # lecture de l'API du mineur
HISTORY_S = 60                 # un point d'historique par minute
HISTORY_DAYS = 400
# période affichée → (durée, taille d'un intervalle du graphique), comme le cockpit Multi-RX
PERIODS = {"1h": (3600, 60), "6h": (6 * 3600, 300), "24h": (86400, 900), "7d": (7 * 86400, 3600),
           "30d": (30 * 86400, 14400)}
MAX_GAP_S = 30.0               # au-delà, un trou entre deux lectures n'est pas compté comme du minage

# Zecnero, d'après https://zecnero.org/mine et https://pool.zecnero.org/api
ALGO = "rx/zecnero2"
POOL_API = "https://pool.zecnero.org/api"
POOL_TTL = 60.0                # la pool demande au plus une requête par minute
OFFICIAL_HOST = "stratum.zecnero.org"
OFFICIAL_PORT_TLS = 3334
OFFICIAL_PORT = 3333
OFFICIAL_FINGERPRINT = "7b9008238d300004c54c1aa4652eaeca6a75263f0bbc0fb37216f329b5fbeb19"
ZATOSHI = Decimal(100_000_000)
BLOCK_TIME_S = 75              # repli si /api/stats ne donne pas coinDifficultyTarget
FOUNDER_SHARE = Decimal("0.03")  # part fondateur prélevée sur chaque bloc (zecnero.org/mine)

MINER_RELEASE = "mainnet-v1.0.0"
DOWNLOAD_BASE = f"https://downloads.zecnero.org/{MINER_RELEASE}/"
MINER_ASSETS = {
    "linux": "xmrig-zecnero-linux-x86_64.tar.xz",
    "win32": "xmrig-zecnero-windows-x86_64.zip",
    "darwin": "xmrig-zecnero-macos.tar.gz",
}
MINER_NAMES = ("xmrig-zecnero", "xmrig-zecnero.exe", "xmrig", "xmrig.exe")
MAX_DOWNLOAD = 64 * 1024 * 1024
STAGING_DIR = ".installation"
XMRIG_API_PORT = 18095
# Windows : codes renvoyés quand l'antivirus bloque ou a supprimé un fichier (ERROR_VIRUS_INFECTED / _DELETED)
WIN_VIRUS_ERRORS = (225, 226)
ANTIVIRUS_DOC = "https://github.com/Patart50/ZMR_cockpit/blob/main/docs/ANTIVIRUS.md"
ANTIVIRUS_HINT = ("Windows Defender (ou votre antivirus) a sans doute mis le mineur en quarantaine : les mineurs sont "
                  "classés « application potentiellement indésirable », c'est un faux positif courant. Autorisez le "
                  "dossier du mineur (bouton « Autoriser le dossier du mineur dans Defender » dans les paramètres), "
                  f"puis réinstallez-le. Explications : {ANTIVIRUS_DOC}")
RANDOMX_L3_PER_THREAD = 2 * 1024 * 1024
HUGEPAGES_BASE = 1168          # dataset (1040) + cache (128) en pages de 2 Mo, plus 1 par thread

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
}
# style-src 'unsafe-inline' : largeurs des barres et couleurs posées en attribut style par la page (pas de script).
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}
TOKEN_PLACEHOLDER = "__COCKPIT_TOKEN__"  # noqa: S105 — marqueur remplacé par le jeton, pas un secret
USER_AGENT = f"zmr-cockpit/{__version__} (+https://github.com/Patart50/ZMR_cockpit)"

# Pas de proxy système pour l'API locale du mineur ; aucune redirection suivie.
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
_WEB = urllib.request.build_opener(_NoRedirect())


# ======================== ADRESSES ========================
BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
BECH32M_CONST = 0x2BC830A3


def _polymod(values: list[int]) -> int:
    gen = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
    chk = 1
    for v in values:
        top = chk >> 25
        chk = ((chk & 0x1FFFFFF) << 5) ^ v
        for i in range(5):
            if (top >> i) & 1:
                chk ^= gen[i]
    return chk


def bech32m_checksum_ok(addr: str, hrp: str) -> bool:
    """Somme de contrôle Bech32m (adresses unifiées : pas de limite de 90 caractères)."""
    if addr != addr.lower() and addr != addr.upper():
        return False
    a = addr.lower()
    sep = a.rfind("1")
    if a[:sep] != hrp or len(a) - sep - 1 < 6:
        return False
    data = [BECH32.find(c) for c in a[sep + 1:]]
    if -1 in data:
        return False
    h = [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]
    return _polymod(h + data) == BECH32M_CONST


def check_address(raw: Any) -> tuple[str | None, str | None]:
    """Adresse de paiement de la pool : unifiée Zecnero « nu1… ». Renvoie (adresse, erreur)."""
    a = str(raw or "").strip()
    if not a:
        return None, "Adresse de paiement manquante."
    low = a.lower()
    if low.startswith("nutest1"):
        return None, "Adresse de testnet (nutest1…) : la pool mainnet la refuse."
    if a.startswith("N1"):
        return None, ("Adresse transparente N1… (minage solo) : la pool ne paie que les adresses unifiées "
                      "(nu1…). Créez-en une avec le portefeuille Zecnero.")
    if low.startswith(("u1", "t1", "t3", "zs1")):
        return None, "Adresse Zcash : la pool Zecnero la refuse. Il faut une adresse Zecnero (nu1…)."
    if not low.startswith("nu1"):
        return None, "Une adresse de paiement Zecnero commence par « nu1 »."
    if len(a) > 1000 or not bech32m_checksum_ok(a, "nu"):
        return None, "Adresse nu1… invalide (somme de contrôle) : recopiez-la depuis votre portefeuille."
    return low, None


# ======================== CONFIGURATION ========================
class ConfigError(Exception):
    pass


RE_WORKER = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
RE_HOSTNAME = re.compile(r"^(?=.{1,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$")
RE_FINGERPRINT = re.compile(r"^[0-9a-f]{64}$")
MAX_POOLS = 5
CONFIG_VERSION = 1


def default_worker() -> str:
    name = re.sub(r"[^A-Za-z0-9_-]", "", socket.gethostname().split(".")[0])[:32]
    return name or "rig1"


def official_pool(tls: bool = True) -> dict:
    return {"name": "Pool officielle Zecnero" + ("" if tls else " (sans TLS)"), "host": OFFICIAL_HOST,
            "port": OFFICIAL_PORT_TLS if tls else OFFICIAL_PORT, "tls": tls,
            "fingerprint": OFFICIAL_FINGERPRINT if tls else "", "user": "", "password": "x", "enabled": True}


def empty_config() -> dict:
    return {
        "version": CONFIG_VERSION,
        "address": "",
        "worker": default_worker(),
        "pools": [official_pool(), official_pool(tls=False)],   # TLS d'abord, port 3333 en secours
        "threads": 0,            # 0 = nombre conseillé pour ce processeur
        "priority": 1,
        "huge_pages": True,
        "miner_path": "",        # vide = mineur installé par le cockpit (dossier miner/)
        "autostart": False,
        "kwh_price": "0",
        "tdp_watts": 65,         # puissance du processeur à pleine charge (TDP)
        "fixed_watts": 0,        # reste du PC : carte mère, RAM, disques, pertes de l'alimentation
        "price_eur": "0",
    }


def _decimal(raw: Any, field: str, lo: Decimal, hi: Decimal) -> str:
    try:
        d = Decimal(str(raw if raw not in (None, "") else "0").replace(",", ".").strip())
    except InvalidOperation:
        raise ConfigError(f"{field} : nombre attendu.") from None
    if not d.is_finite() or d < lo or d > hi:
        raise ConfigError(f"{field} : entre {lo} et {hi}.")
    return format(d.normalize(), "f")


def clean_host(raw: Any) -> str:
    h = str(raw or "").strip().lower()
    for prefix in ("stratum+tcp://", "stratum+ssl://", "stratum+tls://", "tcp://", "ssl://"):
        if h.startswith(prefix):
            h = h[len(prefix):]
    try:
        ipaddress.ip_address(h)
        return h
    except ValueError:
        pass
    if not RE_HOSTNAME.match(h):
        raise ConfigError(f"Hôte de pool invalide : « {raw} ».")
    return h


def validate_pool(data: Any) -> dict:
    if not isinstance(data, dict):
        raise ConfigError("Pool : objet attendu.")
    name = str(data.get("name") or "").strip()[:40] or "Pool"
    host = clean_host(data.get("host"))
    try:
        port = int(data.get("port"))
    except (TypeError, ValueError):
        raise ConfigError(f"{name} : port invalide.") from None
    if not 1 <= port <= 65535:
        raise ConfigError(f"{name} : port entre 1 et 65535.")
    tls = bool(data.get("tls"))
    fp = str(data.get("fingerprint") or "").strip().lower().replace(":", "")
    if fp and not RE_FINGERPRINT.match(fp):
        raise ConfigError(f"{name} : empreinte TLS = 64 caractères hexadécimaux (SHA-256).")
    if fp and not tls:
        raise ConfigError(f"{name} : une empreinte TLS n'a de sens qu'avec TLS activé.")
    user = str(data.get("user") or "").strip()
    if len(user) > 300 or any(c.isspace() for c in user):
        raise ConfigError(f"{name} : identifiant invalide.")
    password = str(data.get("password") if data.get("password") is not None else "x")
    if len(password) > 64:
        raise ConfigError(f"{name} : mot de passe trop long.")
    return {"name": name, "host": host, "port": port, "tls": tls, "fingerprint": fp, "user": user,
            "password": password, "enabled": data.get("enabled", True) is not False}


def validate_config(data: Any, base: dict | None = None) -> dict:
    """Configuration complète, validée champ par champ (lève ConfigError)."""
    if not isinstance(data, dict):
        raise ConfigError("Configuration : objet JSON attendu.")
    cfg = dict(base or empty_config())
    if "address" in data:
        raw = str(data.get("address") or "").strip()
        if raw:
            addr, err = check_address(raw)
            if err:
                raise ConfigError(err)
            cfg["address"] = addr
        else:
            cfg["address"] = ""
    if "worker" in data:
        w = str(data.get("worker") or "").strip()
        if w and not RE_WORKER.match(w):
            raise ConfigError("Nom du worker : 1 à 32 caractères, lettres, chiffres, - ou _.")
        cfg["worker"] = w
    if "pools" in data:
        pools = data.get("pools")
        if not isinstance(pools, list) or not pools:
            raise ConfigError("Au moins une pool est nécessaire.")
        if len(pools) > MAX_POOLS:
            raise ConfigError(f"{MAX_POOLS} pools au maximum.")
        cfg["pools"] = [validate_pool(p) for p in pools]
        if not any(p["enabled"] for p in cfg["pools"]):
            raise ConfigError("Activez au moins une pool.")
    if "threads" in data:
        try:
            t = int(data.get("threads") or 0)
        except (TypeError, ValueError):
            raise ConfigError("Threads : nombre entier attendu.") from None
        if not 0 <= t <= 1024:
            raise ConfigError("Threads : entre 0 (automatique) et 1024.")
        cfg["threads"] = t
    if "priority" in data:
        try:
            p = int(data.get("priority"))
        except (TypeError, ValueError):
            raise ConfigError("Priorité : 0 à 5.") from None
        if not 0 <= p <= 5:
            raise ConfigError("Priorité : 0 à 5.")
        cfg["priority"] = p
    if "huge_pages" in data:
        cfg["huge_pages"] = bool(data.get("huge_pages"))
    if "autostart" in data:
        cfg["autostart"] = bool(data.get("autostart"))
    if "miner_path" in data:
        mp = str(data.get("miner_path") or "").strip().strip('"')
        if mp and not Path(mp).expanduser().is_file():
            raise ConfigError(f"Mineur introuvable : {mp}")
        cfg["miner_path"] = mp
    if "kwh_price" in data:
        cfg["kwh_price"] = _decimal(data.get("kwh_price"), "Prix du kWh", Decimal(0), Decimal(10))
    if "price_eur" in data:
        cfg["price_eur"] = _decimal(data.get("price_eur"), "Cours du ZMR", Decimal(0), Decimal(1_000_000))
    for key, label, hi in (("tdp_watts", "TDP du processeur", 1000), ("fixed_watts", "Watts hors processeur", 2000)):
        if key in data:
            try:
                w = int(Decimal(str(data.get(key) or 0).replace(",", ".")))
            except (InvalidOperation, ValueError):
                raise ConfigError(f"{label} : nombre de watts attendu.") from None
            if not 0 <= w <= hi:
                raise ConfigError(f"{label} : entre 0 et {hi} W.")
            cfg[key] = w
    cfg["version"] = CONFIG_VERSION
    return cfg


def load_config(path: Path) -> dict:
    if not path.exists():
        return empty_config()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ConfigError(f"{path.name} illisible : {e}") from None
    try:
        return validate_config(raw)
    except ConfigError as e:
        raise ConfigError(f"{path.name} : {e}") from None


def save_config(path: Path, cfg: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def stratum_user(pool: dict, address: str, worker: str) -> str:
    """Identifiant envoyé à la pool : « adresse.worker » (format de la pool officielle),
    sauf si la pool a son propre identifiant."""
    if pool.get("user"):
        return pool["user"]
    return f"{address}.{worker}" if worker else address


# ======================== PROCESSEUR ========================
def _run(cmd: list[str], timeout: float = 10.0) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)  # noqa: S603
        return out.stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def is_wsl() -> bool:
    try:
        return "microsoft" in Path("/proc/version").read_text(encoding="utf-8", errors="ignore").lower()
    except OSError:
        return False


def _size_bytes(text: str) -> int | None:
    m = re.match(r"^\s*(\d+)\s*([KMG]?)", text or "")
    if not m:
        return None
    return int(m.group(1)) * {"": 1, "K": 1024, "M": 1024**2, "G": 1024**3}[m.group(2)]


def linux_l3(sys_cpu: Path = Path("/sys/devices/system/cpu")) -> int | None:
    """Cache L3 total : somme des caches distincts (un par CCX sur Ryzen)."""
    seen: dict[str, int] = {}
    for idx in sys_cpu.glob("cpu[0-9]*/cache/index[0-9]*"):
        try:
            if (idx / "level").read_text().strip() != "3":
                continue
            shared = (idx / "shared_cpu_list").read_text().strip()
            size = _size_bytes((idx / "size").read_text())
        except OSError:
            continue
        if size:
            seen[shared] = size
    return sum(seen.values()) or None


def linux_cores(cpuinfo: str) -> int | None:
    pairs, phys = set(), "0"
    for line in cpuinfo.splitlines():
        k, _, v = line.partition(":")
        k = k.strip()
        if k == "physical id":
            phys = v.strip()
        elif k == "core id":
            pairs.add((phys, v.strip()))
    return len(pairs) or None


def read_hugepages(meminfo: str) -> dict:
    vals = {}
    for line in meminfo.splitlines():
        k, _, v = line.partition(":")
        if k in ("HugePages_Total", "HugePages_Free", "Hugepagesize", "MemTotal"):
            vals[k] = int(v.split()[0])
    return {"total": vals.get("HugePages_Total"), "free": vals.get("HugePages_Free"),
            "size_kb": vals.get("Hugepagesize"), "mem_mb": (vals["MemTotal"] // 1024) if "MemTotal" in vals else None}


def detect_cpu(platform: str = sys.platform) -> dict:
    info: dict[str, Any] = {"model": pyplatform.processor() or "Processeur", "cores": None,
                            "threads": os.cpu_count() or 1, "l3": None, "platform": platform,
                            "wsl": False, "hugepages": None, "machine": pyplatform.machine()}
    if platform.startswith("linux"):
        try:
            cpuinfo = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="ignore")
        except OSError:
            cpuinfo = ""
        m = re.search(r"^model name\s*:\s*(.+)$", cpuinfo, re.M)
        if m:
            info["model"] = m.group(1).strip()
        info["cores"] = linux_cores(cpuinfo)
        info["l3"] = linux_l3()
        info["wsl"] = is_wsl()
        try:
            info["hugepages"] = read_hugepages(Path("/proc/meminfo").read_text(encoding="utf-8"))
        except OSError:
            pass
    elif platform == "win32":
        ps = ("Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,"
              "L3CacheSize | ConvertTo-Json -Compress")
        raw = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=15)
        try:
            data = json.loads(raw)
            procs = data if isinstance(data, list) else [data]
            info["model"] = str(procs[0].get("Name") or info["model"]).strip()
            info["cores"] = sum(int(p.get("NumberOfCores") or 0) for p in procs) or None
            info["threads"] = sum(int(p.get("NumberOfLogicalProcessors") or 0) for p in procs) or info["threads"]
            info["l3"] = sum(int(p.get("L3CacheSize") or 0) for p in procs) * 1024 or None
        except (ValueError, TypeError, AttributeError, IndexError):
            pass
    elif platform == "darwin":
        model = _run(["sysctl", "-n", "machdep.cpu.brand_string"]).strip()
        if model:
            info["model"] = model
        for key, field in (("hw.physicalcpu", "cores"), ("hw.logicalcpu", "threads"), ("hw.l3cachesize", "l3")):
            v = _run(["sysctl", "-n", key]).strip()
            if v.isdigit() and int(v) > 0:
                info[field] = int(v)
    return info


def recommend(cpu: dict) -> dict:
    """Réglage conseillé : un thread par 2 Mo de cache L3 (règle RandomX), sans dépasser
    le nombre de threads du processeur. Conseils propres au système."""
    threads = int(cpu.get("threads") or 1)
    cores = int(cpu.get("cores") or threads)
    l3 = cpu.get("l3")
    if l3:
        best = max(1, min(threads, int(l3) // RANDOMX_L3_PER_THREAD))
        why = f"{int(l3) // (1024 * 1024)} Mo de cache L3 ÷ 2 Mo par thread"
    else:
        best = max(1, cores)
        why = "cache L3 inconnu : un thread par cœur"
    hp_needed = HUGEPAGES_BASE + best
    tips: list[dict] = []
    plat = cpu.get("platform", "")
    hp = cpu.get("hugepages") or {}
    if plat.startswith("linux"):
        total = hp.get("total") or 0
        if total < hp_needed:
            tips.append({"level": "warn", "title": "Activer les huge pages (+20 à 30 %)",
                         "text": f"{total} pages réservées, il en faut au moins {hp_needed}. Commande (mot de passe "
                                 "demandé, à refaire après chaque redémarrage) :",
                         "command": f"sudo sysctl -w vm.nr_hugepages={hp_needed + 100}"})
        else:
            tips.append({"level": "ok", "title": "Huge pages réservées", "text": f"{total} pages de 2 Mo."})
        if cpu.get("wsl"):
            tips.append({"level": "info", "title": "WSL : MSR impossible",
                         "text": "Sous WSL, Windows bloque l'optimisation MSR : le message « FAILED TO APPLY MSR MOD » "
                                 "est normal. Pour quelques % de plus, lancez plutôt le cockpit sous Windows "
                                 "directement."})
            if (hp.get("mem_mb") or 0) < 4096:
                tips.append({"level": "warn", "title": "Mémoire WSL trop petite",
                             "text": "RandomX a besoin d'environ 2,5 Go. Dans %UserProfile%\\.wslconfig, mettez "
                                     "[wsl2] puis memory=6GB, et lancez wsl --shutdown."})
        else:
            tips.append({"level": "info", "title": "MSR (+5 à 15 %)",
                         "text": "Le mineur applique l'optimisation MSR s'il est lancé en root. Facultatif : "
                                 "lancez le cockpit avec sudo seulement si vous savez pourquoi."})
    elif plat == "win32":
        tips.append({"level": "info", "title": "Huge pages sous Windows (+20 à 30 %)",
                     "text": "Lancez une fois le cockpit en administrateur (clic droit sur lancer-windows.bat > "
                             "Exécuter en tant qu'administrateur) : le mineur s'accorde le droit « Verrouiller les "
                             "pages en mémoire ». Redémarrez ensuite le PC. L'administrateur permet aussi le MSR."})
        tips.append({"level": "info", "title": "Antivirus",
                     "text": "Windows Defender classe souvent les mineurs comme « application potentiellement "
                             "indésirable » et peut supprimer xmrig-zecnero.exe. Dans les paramètres, le bouton "
                             "« Autoriser le dossier du mineur dans Defender » ajoute une exclusion pour ce seul "
                             "dossier (Windows demande votre accord). Voir docs/ANTIVIRUS.md."})
    elif plat == "darwin":
        tips.append({"level": "info", "title": "macOS",
                     "text": "Pas de huge pages ni de MSR sous macOS : le hashrate est plus bas qu'à matériel égal "
                             "sous Linux ou Windows."})
    tips.append({"level": "info", "title": "Alimentation et chaleur",
                 "text": "Sur un portable : branché sur secteur, mode d'énergie « Performances ». Si le hashrate "
                         "baisse au bout de 10 minutes, le processeur chauffe : essayez un thread de moins."})
    if threads > best:
        tips.append({"level": "info", "title": "Plus de threads ≠ plus de hashrate",
                     "text": f"Au-delà de {best} threads, le cache L3 est saturé : le hashrate stagne ou baisse, "
                             "et la consommation augmente."})
    return {"threads": best, "why": why, "hugepages_needed": hp_needed, "tips": tips}


# ======================== SYSTÈME (température, CPU, RAM) ========================
TEMP_SENSORS = ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz")


def parse_proc_stat(text: str) -> list[tuple[int, int]]:
    """/proc/stat → [(occupé, total)] : d'abord l'ensemble, puis chaque thread logique."""
    out = []
    for line in text.splitlines():
        if not line.startswith("cpu"):
            continue
        parts = line.split()
        try:
            v = [int(x) for x in parts[1:9]]
        except ValueError:
            continue
        idle = v[3] + (v[4] if len(v) > 4 else 0)
        out.append((sum(v) - idle, sum(v)))
    return out


def parse_meminfo_ram(text: str) -> dict:
    vals = {}
    for line in text.splitlines():
        k, _, v = line.partition(":")
        if k in ("MemTotal", "MemAvailable", "MemFree"):
            vals[k] = int(v.split()[0])
    total = vals.get("MemTotal")
    avail = vals.get("MemAvailable", vals.get("MemFree"))
    if not total or avail is None:
        return {}
    return {"ram": round(100 * (total - avail) / total, 1), "ram_total_gb": round(total / 1048576, 1)}


def linux_temp(hwmon: Path = Path("/sys/class/hwmon"), thermal: Path = Path("/sys/class/thermal")) -> float | None:
    """Température du processeur (°C) : capteur hwmon connu, sinon zone thermique x86_pkg_temp."""
    found: dict[str, float] = {}
    try:
        for d in sorted(hwmon.iterdir()):
            try:
                name = (d / "name").read_text().strip()
            except OSError:
                continue
            if name not in TEMP_SENSORS:
                continue
            vals = []
            for f in d.glob("temp*_input"):
                try:
                    vals.append(int(f.read_text().strip()) / 1000)
                except (OSError, ValueError):
                    pass
            if vals:
                found.setdefault(name, max(vals))
    except OSError:
        pass
    for name in TEMP_SENSORS:
        if name in found and 0 < found[name] < 150:
            return round(found[name], 1)
    try:
        zones = sorted(thermal.glob("thermal_zone*"))
    except OSError:
        zones = []
    for want in ("x86_pkg_temp", None):
        for z in zones:
            try:
                kind = (z / "type").read_text().strip()
                t = int((z / "temp").read_text().strip()) / 1000
            except (OSError, ValueError):
                continue
            if (want is None or kind == want) and 0 < t < 150:
                return round(t, 1)
    return None


class SystemStats:
    """Charge CPU (totale et par thread), RAM et température, sans dépendance.

    psutil est utilisé s'il est installé (Windows, macOS) ; sous Linux, /proc et /sys suffisent.
    Sous Windows sans psutil : CPU et RAM par l'API Windows, pas de température. Sous WSL,
    Windows ne transmet pas la température au noyau Linux : elle reste « N/A ».
    """

    def __init__(self, platform: str = sys.platform, proc: Path = Path("/proc")):
        self.platform = platform
        self.proc = proc
        self.prev: list[tuple[int, int]] | None = None
        self.prev_win: tuple[int, int] | None = None
        try:
            import psutil  # type: ignore[import-not-found]
            self.psutil = psutil
            psutil.cpu_percent(percpu=True)
        except Exception:  # noqa: BLE001 — module facultatif
            self.psutil = None

    def read(self) -> dict:
        out: dict[str, Any] = {"cpu": None, "cores": [], "ram": None, "ram_total_gb": None, "temp": None}
        if self.platform.startswith("linux"):
            try:
                cur = parse_proc_stat((self.proc / "stat").read_text())
                if self.prev and len(self.prev) == len(cur):
                    pct = [round(100 * (b - pb) / (t - pt), 1) if t > pt else 0.0
                           for (b, t), (pb, pt) in zip(cur, self.prev, strict=True)]
                    out["cpu"], out["cores"] = pct[0], pct[1:]
                self.prev = cur
            except OSError:
                pass
            try:
                out.update(parse_meminfo_ram((self.proc / "meminfo").read_text()))
            except OSError:
                pass
            out["temp"] = linux_temp()
            return out
        if self.psutil:
            ps = self.psutil
            try:
                cores = ps.cpu_percent(percpu=True)
                out["cores"] = [round(c, 1) for c in cores]
                out["cpu"] = round(sum(cores) / len(cores), 1) if cores else None
                vm = ps.virtual_memory()
                out["ram"], out["ram_total_gb"] = round(vm.percent, 1), round(vm.total / 2**30, 1)
                temps = getattr(ps, "sensors_temperatures", lambda: {})() or {}
                for key in TEMP_SENSORS:
                    if temps.get(key):
                        out["temp"] = round(max(t.current for t in temps[key]), 1)
                        break
            except Exception:  # noqa: BLE001, S110 — capteurs absents selon la machine
                pass
            return out
        if self.platform == "win32":
            out.update(self._windows())
        return out

    def _windows(self) -> dict:
        import ctypes
        from ctypes import wintypes

        out: dict[str, Any] = {}
        idle, kern, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        if k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)):
            def val(ft):
                return (ft.dwHighDateTime << 32) | ft.dwLowDateTime
            i, total = val(idle), val(kern) + val(user)   # le temps noyau inclut le temps inactif
            if self.prev_win and total > self.prev_win[1]:
                di, dt = i - self.prev_win[0], total - self.prev_win[1]
                out["cpu"] = round(100 * (dt - di) / dt, 1)
            self.prev_win = (i, total)

        class MemStatus(ctypes.Structure):
            _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MemStatus()
        m.dwLength = ctypes.sizeof(MemStatus)
        if k32.GlobalMemoryStatusEx(ctypes.byref(m)):
            out["ram"], out["ram_total_gb"] = float(m.dwMemoryLoad), round(m.ullTotalPhys / 2**30, 1)
        return out


def power_watts(cfg: dict, cpu_pct: float | None) -> tuple[float, float]:
    """Puissance estimée = TDP × charge CPU + watts hors processeur (estimation, pas une mesure)."""
    tdp, fixed = float(cfg.get("tdp_watts") or 0), float(cfg.get("fixed_watts") or 0)
    return round(tdp * (cpu_pct or 0) / 100 + fixed, 1), tdp + fixed


# ======================== MINEUR : INSTALLATION ========================
class MinerError(Exception):
    pass


def _download(url: str, limit: int = MAX_DOWNLOAD, opener=None, timeout: float = 60.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 — URL https fixe
    try:
        with (opener or _WEB).open(req, timeout=timeout) as resp:
            data = resp.read(limit + 1)
    except (OSError, ValueError) as e:
        raise MinerError(f"Téléchargement impossible ({url}) : {e}") from None
    if len(data) > limit:
        raise MinerError(f"Fichier trop gros : {url}")
    return data


def parse_sha256sums(text: str) -> dict[str, str]:
    """Lignes « empreinte  nom » ou « empreinte *nom » (fins de ligne Windows tolérées)."""
    out = {}
    for line in text.replace("\r", "").splitlines():
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(\S.*)$", line.strip())
        if m:
            out[m.group(2).strip()] = m.group(1).lower()
    return out


def _safe_member(name: str) -> bool:
    p = Path(name)
    return not p.is_absolute() and ".." not in p.parts and not name.startswith(("/", "\\"))


def extract_archive(data: bytes, name: str, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for m in z.infolist():
                if not _safe_member(m.filename):
                    raise MinerError(f"Archive refusée : chemin suspect {m.filename}")
            z.extractall(dest)  # noqa: S202 — chemins vérifiés ci-dessus
        return
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as t:
        members = t.getmembers()
        for m in members:
            if not _safe_member(m.name) or m.issym() or m.islnk() or m.isdev():
                raise MinerError(f"Archive refusée : élément suspect {m.name}")
        if hasattr(tarfile, "data_filter"):
            t.extractall(dest, filter="data")
        else:  # Python sans filtre d'extraction : membres déjà vérifiés
            t.extractall(dest)  # noqa: S202


def find_miner(root: Path) -> Path | None:
    if not root.is_dir():
        return None
    for name in MINER_NAMES:
        for p in sorted(root.rglob(name)):
            if p.is_file() and STAGING_DIR not in p.relative_to(root).parts:
                return p
    return None


def install_miner(dest: Path, platform: str = sys.platform, opener=None) -> dict:
    """Télécharge xmrig-zecnero depuis downloads.zecnero.org, vérifie son empreinte SHA-256
    (fichier SHA256SUMS de la même version), puis l'extrait dans dest."""
    key = "linux" if platform.startswith("linux") else platform
    asset = MINER_ASSETS.get(key)
    if not asset:
        raise MinerError(f"Pas de mineur officiel pour ce système ({platform}).")
    machine = pyplatform.machine().lower()
    if key in ("linux", "win32") and machine not in ("x86_64", "amd64", ""):
        raise MinerError(f"Processeur {machine} : le mineur officiel existe seulement en x86_64.")
    sums = parse_sha256sums(_download(DOWNLOAD_BASE + "SHA256SUMS", 1024 * 1024, opener).decode("utf-8", "replace"))
    expected = sums.get(asset)
    if not expected:
        raise MinerError(f"{asset} absent de SHA256SUMS : téléchargement annulé.")
    data = _download(DOWNLOAD_BASE + asset, MAX_DOWNLOAD, opener)
    got = hashlib.sha256(data).hexdigest()
    if got != expected:
        raise MinerError(f"Empreinte SHA-256 incorrecte pour {asset} (attendue {expected}, obtenue {got}) : "
                         "fichier rejeté.")
    # Extraction dans un sous-dossier de dest : une exclusion antivirus posée sur dest couvre aussi cette étape.
    dest.mkdir(parents=True, exist_ok=True)
    tmp = dest / STAGING_DIR
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        extract_archive(data, asset, tmp)
    except OSError as e:
        shutil.rmtree(tmp, ignore_errors=True)
        if key == "win32" and getattr(e, "winerror", None) in WIN_VIRUS_ERRORS:
            raise MinerError(f"Extraction bloquée par l'antivirus. {ANTIVIRUS_HINT}") from None
        raise
    binary = find_miner(tmp)
    if not binary:
        shutil.rmtree(tmp, ignore_errors=True)
        if key == "win32":   # archive vérifiée par SHA-256 : si l'exe manque, l'antivirus l'a retiré
            raise MinerError(f"xmrig-zecnero.exe a disparu juste après l'extraction. {ANTIVIRUS_HINT}")
        raise MinerError("Mineur absent de l'archive téléchargée.")
    for child in dest.iterdir():
        if child.name == STAGING_DIR:
            continue
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child, ignore_errors=True)
        else:
            child.unlink(missing_ok=True)
    for child in tmp.iterdir():
        os.replace(child, dest / child.name)
    tmp.rmdir()
    binary = find_miner(dest)
    if not binary:
        raise MinerError(f"Mineur introuvable après installation. {ANTIVIRUS_HINT if key == 'win32' else ''}".strip())
    if key != "win32":
        binary.chmod(0o755)
    return {"path": str(binary), "sha256": got, "release": MINER_RELEASE, "asset": asset}


def _ps_quote(text: str) -> str:
    """Chaîne PowerShell entre apostrophes (PowerShell compte aussi les apostrophes typographiques)."""
    for q in ("'", "\u2018", "\u2019", "\u201a", "\u201b"):
        text = text.replace(q, q + q)
    return "'" + text + "'"


def defender_exclusion_command(folder: Path) -> list[str]:
    """Commande qui ouvre l'invite Windows (UAC) puis ajoute folder, et lui seul, aux exclusions de Defender.

    Code de sortie : 0 ajoutée, 2 invite refusée, 3 Defender a refusé (antivirus tiers, stratégie d'entreprise…)."""
    inner = ("$ErrorActionPreference = 'Stop'; try { Add-MpPreference -ExclusionPath "
             f"{_ps_quote(str(folder))}; exit 0 }} catch {{ exit 3 }}")
    enc = base64.b64encode(inner.encode("utf-16-le")).decode("ascii")
    outer = ("try { $p = Start-Process -FilePath powershell.exe -Verb RunAs -Wait -PassThru -WindowStyle Hidden "
             f"-ArgumentList '-NoProfile','-NonInteractive','-EncodedCommand','{enc}'; exit $p.ExitCode }} "
             "catch { exit 2 }")
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", outer]


def add_defender_exclusion(folder: Path, platform: str = sys.platform, run=subprocess.run) -> str:
    """Exclusion Defender limitée au dossier du mineur, après accord de l'utilisateur dans l'invite Windows."""
    if platform != "win32":
        raise MinerError("L'exclusion Windows Defender ne concerne que Windows.")
    folder.mkdir(parents=True, exist_ok=True)
    kwargs: dict[str, Any] = {"capture_output": True, "timeout": 300, "check": False}
    if sys.platform == "win32":
        kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW : seule l'invite UAC s'affiche
    try:
        code = run(defender_exclusion_command(folder), **kwargs).returncode  # noqa: S603
    except (OSError, subprocess.SubprocessError) as e:
        raise MinerError(f"PowerShell introuvable ou bloqué ({e}). Ajoutez l'exclusion à la main : {ANTIVIRUS_DOC}") \
            from None
    if code == 0:
        return f"Dossier {folder} ajouté aux exclusions de Windows Defender. Réinstallez le mineur s'il a disparu."
    if code == 2:
        raise MinerError("Invite administrateur refusée ou fermée : aucune exclusion ajoutée.")
    raise MinerError("Windows Defender a refusé l'exclusion (antivirus tiers actif, ou PC géré par une entreprise). "
                     f"Voir {ANTIVIRUS_DOC}")


# ======================== MINEUR : LANCEMENT ========================
def xmrig_config(cfg: dict, threads: int, log_file: Path, token: str, wsl: bool) -> dict:
    pools = []
    for p in cfg["pools"]:
        if not p.get("enabled", True):
            continue
        entry = {"algo": ALGO, "url": f"{p['host']}:{p['port']}",
                 "user": stratum_user(p, cfg["address"], cfg.get("worker", "")),
                 "pass": p.get("password") or "x", "keepalive": True, "enabled": True, "tls": bool(p.get("tls"))}
        if p.get("tls") and p.get("fingerprint"):
            entry["tls-fingerprint"] = p["fingerprint"]
        pools.append(entry)
    return {
        "autosave": False,
        "background": False,
        "colors": False,
        "donate-level": 0,
        "log-file": str(log_file),
        "print-time": 60,
        "retries": 5,
        "retry-pause": 5,
        # restricted False : pause / reprise par l'API. Elle reste sur 127.0.0.1 et exige le jeton.
        "http": {"enabled": True, "host": "127.0.0.1", "port": XMRIG_API_PORT, "access-token": token,
                 "restricted": False},
        "cpu": {"enabled": True, "huge-pages": bool(cfg.get("huge_pages", True)), "huge-pages-jit": False,
                "priority": int(cfg.get("priority", 1)), "yield": True, "rx": [-1] * max(1, threads)},
        "randomx": {"init": -1, "mode": "auto", "1gb-pages": False, "rdmsr": not wsl, "wrmsr": not wsl,
                    "numa": True},
        "opencl": False,
        "cuda": False,
        "pools": pools,
    }


def _pid_alive(pid: int, marker: str) -> bool:
    """Le processus pid existe-t-il, et est-ce bien notre mineur (marker dans sa ligne de commande) ?"""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        out = _run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"])
        return str(pid) in out and "xmrig" in out.lower()
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    proc = Path(f"/proc/{pid}/cmdline")
    if proc.exists():
        try:
            return marker in proc.read_bytes().replace(b"\0", b" ").decode("utf-8", "ignore")
        except OSError:
            return False
    return marker in _run(["ps", "-p", str(pid), "-o", "command="])


class Miner:
    def __init__(self, data_dir: Path):
        self.dir = data_dir
        self.install_dir = data_dir / "miner"
        self.config_file = data_dir / "xmrig-zecnero.json"
        self.log_file = data_dir / "logs" / "miner.log"
        self.launch_log = data_dir / "logs" / "miner-launch.log"
        self.pid_file = data_dir / "miner.pid"
        self.proc: subprocess.Popen | None = None
        self.lock = threading.Lock()

    def binary(self, cfg: dict) -> Path | None:
        if cfg.get("miner_path"):
            p = Path(cfg["miner_path"]).expanduser()
            return p if p.is_file() else None
        return find_miner(self.install_dir)

    def leftovers(self) -> bool:
        """Des fichiers du mineur restent (DLL, pilote…) mais plus l'exécutable : signe d'une quarantaine."""
        try:
            return self.install_dir.is_dir() and any(p.name != STAGING_DIR for p in self.install_dir.iterdir())
        except OSError:
            return False

    def _token(self) -> str:
        try:
            return json.loads(self.config_file.read_text(encoding="utf-8"))["http"]["access-token"]
        except (OSError, ValueError, KeyError, TypeError):
            return ""

    def pid(self) -> int:
        if self.proc and self.proc.poll() is None:
            return self.proc.pid
        try:
            pid = int(self.pid_file.read_text().strip())
        except (OSError, ValueError):
            return 0
        return pid if _pid_alive(pid, self.config_file.name) else 0

    def running(self) -> bool:
        return self.pid() > 0

    def start(self, cfg: dict, threads: int, wsl: bool) -> str:
        with self.lock:
            if not cfg.get("address"):
                raise MinerError("Renseignez d'abord votre adresse de paiement nu1… dans les paramètres.")
            binary = self.binary(cfg)
            if not binary:
                msg = "Mineur xmrig-zecnero introuvable : installez-le depuis les paramètres."
                if sys.platform == "win32" and not cfg.get("miner_path") and self.install_dir.is_dir():
                    msg += f" S'il était déjà installé : {ANTIVIRUS_HINT}"
                raise MinerError(msg)
            if self.running():
                raise MinerError("Le mineur tourne déjà.")
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            doc = xmrig_config(cfg, threads, self.log_file, secrets.token_urlsafe(24), wsl)
            self.config_file.write_text(json.dumps(doc, indent=2), encoding="utf-8")
            kwargs: dict[str, Any] = {"cwd": str(binary.parent), "stdin": subprocess.DEVNULL}
            if sys.platform == "win32":
                kwargs["creationflags"] = 0x08000000 | 0x00000200  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
            else:
                kwargs["start_new_session"] = True
            try:
                with open(self.launch_log, "wb") as out:
                    self.proc = subprocess.Popen(  # noqa: S603 — binaire choisi par l'utilisateur
                        [str(binary), "--config", str(self.config_file), "--no-color"],
                        stdout=out, stderr=subprocess.STDOUT, **kwargs)
            except OSError as e:
                if getattr(e, "winerror", None) in WIN_VIRUS_ERRORS:
                    raise MinerError(f"Lancement bloqué par l'antivirus. {ANTIVIRUS_HINT}") from None
                raise MinerError(f"Impossible de lancer {binary} : {e}") from None
            # Une config, un binaire ou une pool refusés font quitter le mineur en quelques secondes.
            for _ in range(8):
                time.sleep(0.5)
                if self.proc.poll() is not None:
                    break
            if self.proc.poll() is not None:
                tail = " | ".join(tail_lines(self.launch_log, 4)) or "aucune sortie"
                code = self.proc.returncode
                self.proc = None
                raise MinerError(f"Le mineur s'est arrêté au démarrage (code {code}) : {tail}")
            self.pid_file.write_text(str(self.proc.pid))
            return f"Mineur démarré ({threads} threads)."

    def stop(self, timeout: float = 8.0) -> str:
        with self.lock:
            pid = self.pid()
            if not pid:
                self.proc = None
                return "Le mineur était déjà arrêté."
            if self.proc and self.proc.pid == pid:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(5)
            elif sys.platform == "win32":
                _run(["taskkill", "/PID", str(pid), "/T", "/F"])
            else:
                try:
                    os.kill(pid, 15)
                    for _ in range(int(timeout * 4)):
                        time.sleep(0.25)
                        if not _pid_alive(pid, self.config_file.name):
                            break
                    else:
                        os.kill(pid, 9)
                except OSError:
                    pass
            self.proc = None
            self.pid_file.unlink(missing_ok=True)
            return "Mineur arrêté."

    def rpc(self, method: str, timeout: float = 3.0) -> bool:
        """Commande JSON-RPC du mineur (pause, resume)."""
        body = json.dumps({"id": 1, "jsonrpc": "2.0", "method": method}).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{XMRIG_API_PORT}/json_rpc", data=body,  # noqa: S310
                                     headers={"Authorization": f"Bearer {self._token()}",
                                              "Content-Type": "application/json"})
        try:
            with _LOCAL.open(req, timeout=timeout) as resp:
                out = json.loads(resp.read(64 * 1024))
        except (OSError, ValueError):
            return False
        return isinstance(out, dict) and "error" not in out

    def summary(self, timeout: float = 2.0) -> dict | None:
        token = self._token()
        req = urllib.request.Request(f"http://127.0.0.1:{XMRIG_API_PORT}/2/summary",  # noqa: S310
                                     headers={"Authorization": f"Bearer {token}"})
        try:
            with _LOCAL.open(req, timeout=timeout) as resp:
                return json.loads(resp.read(512 * 1024))
        except (OSError, ValueError):
            return None


def tail_lines(path: Path, n: int = 80) -> list[str]:
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 64 * 1024))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []
    ansi = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
    return [ansi.sub("", ln).rstrip() for ln in lines if ln.strip()][-n:]


def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and f not in (float("inf"), float("-inf")) else None


def parse_summary(s: dict | None) -> dict | None:
    """Résumé XMRig (/2/summary) réduit à ce qu'affiche la page."""
    if not isinstance(s, dict):
        return None
    def section(key: str) -> dict:
        v = s.get(key)
        return v if isinstance(v, dict) else {}

    def as_list(v: Any) -> list:
        return v if isinstance(v, list) else []

    hr = as_list(section("hashrate").get("total"))
    res = section("results")
    conn = section("connection")
    cpu = section("cpu")
    hp = s.get("hugepages")
    hp_pct = None
    if isinstance(hp, list) and len(hp) == 2 and _num(hp[1]):
        hp_pct = round(100 * (_num(hp[0]) or 0) / _num(hp[1]))
    elif isinstance(hp, bool):
        hp_pct = 100 if hp else 0
    return {
        "hr10s": _num(hr[0]) if len(hr) > 0 else None,
        "hr60s": _num(hr[1]) if len(hr) > 1 else None,
        "hr15m": _num(hr[2]) if len(hr) > 2 else None,
        "hr_max": _num(section("hashrate").get("highest")),
        "accepted": int(conn.get("accepted") or res.get("shares_good") or 0),
        "rejected": int(conn.get("rejected") or 0),
        "shares_total": int(res.get("shares_total") or 0),
        "diff": _num(res.get("diff_current") or conn.get("diff")),
        "best": [int(b) for b in as_list(res.get("best")) if _num(b)][:10],
        "avg_time": _num(res.get("avg_time_ms") or res.get("avg_time")),
        "pool": str(conn.get("pool") or "")[:200],
        "tls": conn.get("tls"),
        "ping": _num(conn.get("ping")),
        "pool_uptime": _num(conn.get("uptime")),
        "failures": int(conn.get("failures") or 0),
        "uptime": _num(s.get("uptime")),
        "algo": str(s.get("algo") or conn.get("algo") or "")[:40],
        "version": str(s.get("version") or "")[:40],
        "hugepages_pct": hp_pct,
        "msr": cpu.get("msr"),
        # XMRig donne ici le nombre de threads logiques du processeur (un entier), pas les threads de minage :
        # seule une liste (anciennes versions) les décrit. Sinon la page affiche le réglage du cockpit.
        "threads": len(cpu["threads"]) or None if isinstance(cpu.get("threads"), list) else None,
        "cpu_brand": str(cpu.get("brand") or "")[:120],
        "paused": bool(s.get("paused")),
    }


# ======================== POOL OFFICIELLE ========================
def fetch_json(url: str, timeout: float = 10.0, opener=None) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})  # noqa: S310
    try:
        with (opener or _WEB).open(req, timeout=timeout) as resp:
            return json.loads(resp.read(2 * 1024 * 1024))
    except urllib.error.HTTPError as e:
        reason = ""
        try:
            body = json.loads(e.read(4096) or b"{}")
            reason = str(body.get("error") or body.get("message") or "")[:200]
        except (ValueError, OSError, AttributeError):
            pass
        raise MinerError(f"HTTP {e.code}{' : ' + reason if reason else ''}") from None
    except (OSError, ValueError) as e:
        raise MinerError(str(e)) from None


def _zmr(v: Any, units: Decimal = ZATOSHI) -> str | None:
    """Montant entier en zatoshis → texte en ZMR (sans passer par un flottant)."""
    try:
        d = Decimal(str(v))
    except (InvalidOperation, TypeError):
        return None
    if not d.is_finite():
        return None
    return format((d / units).quantize(Decimal("0.00000001")).normalize(), "f")


def parse_pool_stats(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise MinerError("Réponse /api/stats inattendue.")
    c, p, n = raw.get("config") or {}, raw.get("pool") or {}, raw.get("network") or {}
    units = Decimal(str(c.get("coinUnits") or ZATOSHI))
    return {
        "algorithm": str(c.get("algorithm") or "")[:40],
        "fee": _num(c.get("fee")),
        "payout_scheme": str(c.get("payoutScheme") or "")[:20],
        "min_payment": _zmr(c.get("minPaymentThreshold"), units),
        "maturity": c.get("maturity"),
        "block_time": int(_num(c.get("coinDifficultyTarget")) or BLOCK_TIME_S),
        "units": str(units),
        "pool_hashrate": _num(p.get("hashrate")),
        "pool_miners": p.get("miners"),
        "pool_workers": p.get("workers"),
        "pool_blocks": p.get("totalBlocks"),
        "last_block": (_num(p.get("lastBlockFound")) or 0) / 1000 or None,   # millisecondes, en texte
        "height": n.get("height"),
        "net_difficulty": _num(n.get("difficulty")),
        "net_hashrate": _num(n.get("hashrate")),
        "reward": _zmr(n.get("reward"), units),
        # Part du hashrate réseau détenue par la pool (0 à 1), publiée sous « warning.networkShare ».
        "pool_share": _num((raw.get("warning") or {}).get("networkShare")) if isinstance(raw.get("warning"), dict)
        else None,
    }


def parse_pool_miner(raw: Any, units: Decimal = ZATOSHI) -> dict:
    if not isinstance(raw, dict):
        raise MinerError("Réponse /api/miner inattendue.")
    m = raw.get("miner") if isinstance(raw.get("miner"), dict) else raw
    workers = []
    for w in (m.get("workers") or [])[:50]:
        if isinstance(w, dict):
            workers.append({"name": str(w.get("name") or "")[:40], "hashrate": _num(w.get("hashrate")),
                            "hashrate_1h": _num(w.get("hashrate_1h")), "shares_1h": w.get("shares_1h"),
                            "last_share": _num(w.get("last_share"))})
    payments = []
    for pay in (m.get("payments") or [])[:10]:
        if isinstance(pay, dict):
            payments.append({"time": _num(pay.get("time")), "amount": _zmr(pay.get("amount"), units),
                             "status": str(pay.get("status") or "")[:20], "txid": str(pay.get("txid") or "")[:80]})
    return {
        "hashrate": _num(m.get("hashrate")),
        "hashrate_1h": _num(m.get("hashrate_1h")),
        "balance": _zmr(m.get("balance") or 0, units),
        "immature": _zmr(m.get("immature") or 0, units),
        "paid": _zmr(m.get("paid") or 0, units),
        "in_flight": _zmr(m.get("in_flight") or 0, units),
        "confirming": _zmr(m.get("confirming") or 0, units),
        "blocks_found": m.get("blocks_found") or 0,
        "workers": workers,
        "payments": payments,
    }


class PoolApi:
    """Lecture de pool.zecnero.org, mise en cache 60 s (demande de la pool)."""

    def __init__(self, base: str = POOL_API, fetch=fetch_json):
        self.base = base.rstrip("/")
        self.fetch = fetch
        self.cache: dict[str, tuple[float, Any, str | None]] = {}
        self.lock = threading.Lock()

    def _get(self, path: str, parse, now: float | None = None):
        now = time.time() if now is None else now
        with self.lock:
            hit = self.cache.get(path)
            if hit and now - hit[0] < POOL_TTL:
                return hit[1], hit[2], hit[0]
        try:
            value, err = parse(self.fetch(self.base + path)), None
        except MinerError as e:
            value, err = (hit[1] if hit else None), str(e)
        with self.lock:
            self.cache[path] = (now, value, err)
        return value, err, now

    def stats(self, now: float | None = None):
        return self._get("/stats", parse_pool_stats, now)

    def miner(self, address: str, units: Decimal = ZATOSHI, now: float | None = None):
        return self._get("/miner/" + urllib.parse.quote(address, safe=""), lambda r: parse_pool_miner(r, units), now)


def economics(hashrate: float | None, stats: dict | None, cfg: dict, watts: float | None = None) -> dict:
    """Estimation des gains par jour (moyenne statistique, frais de pool et part fondateur déduits)."""
    out: dict[str, Any] = {"zmr_day": None, "eur_day": None, "power_eur_day": None, "net_eur_day": None,
                           "kwh_day": None, "watts": watts}
    kwh_price = Decimal(cfg.get("kwh_price") or "0")
    if watts:
        kwh = Decimal(str(watts)) * 24 / 1000
        out["kwh_day"] = format(kwh.quantize(Decimal("0.01")), "f")
        out["power_eur_day"] = format((kwh * kwh_price).quantize(Decimal("0.0001")), "f")
    if not (hashrate and stats and stats.get("net_hashrate") and stats.get("reward")):
        return out
    share = Decimal(str(hashrate)) / Decimal(str(stats["net_hashrate"]))
    blocks = Decimal(86400) / Decimal(stats.get("block_time") or BLOCK_TIME_S)
    fee = Decimal(str(stats.get("fee") or 0)) / 100
    zmr = share * blocks * Decimal(stats["reward"]) * (1 - fee) * (1 - FOUNDER_SHARE)
    out["zmr_day"] = format(zmr.quantize(Decimal("0.00000001")).normalize(), "f")
    price = Decimal(cfg.get("price_eur") or "0")
    if price:
        eur = zmr * price
        out["eur_day"] = format(eur.quantize(Decimal("0.0001")), "f")
        if out["power_eur_day"] is not None:
            out["net_eur_day"] = format((eur - Decimal(out["power_eur_day"])).quantize(Decimal("0.0001")), "f")
    return out


# ======================== HISTORIQUE ========================
class History:
    """Une ligne par minute de minage : hashrate moyen et pic, CPU, température max, énergie, gains espérés."""

    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS minutes (ts INTEGER PRIMARY KEY, n INTEGER, hs_sum REAL, "
                       "hs_max REAL, cpu_sum REAL, temp_max REAL, secs REAL, wh REAL, coins REAL, pool_hr REAL)")

    def _db(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    def add(self, now: float, hs: float, cpu: float | None, temp: float | None, dt: float, wh: float, coins: float,
            pool_hr: float | None = None) -> None:
        """Ajoute une lecture (dt secondes de minage) à la minute en cours."""
        minute = int(now // HISTORY_S * HISTORY_S)
        with self.lock, self._db() as db:
            db.execute("INSERT INTO minutes VALUES (?,1,?,?,?,?,?,?,?,?) ON CONFLICT(ts) DO UPDATE SET n = n + 1, "
                       "hs_sum = hs_sum + excluded.hs_sum, hs_max = MAX(hs_max, excluded.hs_max), "
                       "cpu_sum = cpu_sum + excluded.cpu_sum, temp_max = MAX(temp_max, excluded.temp_max), "
                       "secs = secs + excluded.secs, wh = wh + excluded.wh, coins = coins + excluded.coins, "
                       "pool_hr = COALESCE(excluded.pool_hr, pool_hr)",
                       (minute, hs, hs, cpu or 0.0, temp or 0.0, dt, wh, coins, pool_hr))

    def purge(self, now: float) -> None:
        with self.lock, self._db() as db:
            db.execute("DELETE FROM minutes WHERE ts < ?", (int(now - HISTORY_DAYS * 86400),))

    @staticmethod
    def _money(coins: float, wh: float, cfg: dict) -> dict:
        price, kwh = float(cfg.get("price_eur") or 0), float(cfg.get("kwh_price") or 0)
        eur = coins * price if price else None
        cost = wh / 1000 * kwh
        return {"coins": coins, "eur": eur, "cost": cost, "kwh": wh / 1000,
                "profit": (eur - cost) if eur is not None else None}

    def series(self, period: str, cfg: dict | None = None, now: float | None = None) -> dict:
        if period not in PERIODS:
            raise ConfigError("Période inconnue.")
        span, bucket = PERIODS[period]
        cfg = cfg or {}
        now = time.time() if now is None else now
        t0 = int(now - span) // bucket * bucket
        with self.lock, self._db() as db:
            rows = db.execute("SELECT (ts / ?) * ? AS b, SUM(n), SUM(hs_sum), MAX(hs_max), SUM(cpu_sum), "
                              "MAX(temp_max), SUM(secs), SUM(wh), SUM(coins), AVG(pool_hr) FROM minutes WHERE ts >= ? "
                              "GROUP BY b ORDER BY b", (bucket, bucket, t0)).fetchall()
        points = []
        for b, n, hs_sum, hs_max, cpu_sum, temp_max, secs, wh, coins, pool_hr in rows:
            m = self._money(coins or 0, wh or 0, cfg)
            points.append({"t": b, "hs": hs_sum / n if n else None, "hs_max": hs_max,
                           "cpu": cpu_sum / n if n else None, "temp": temp_max or None,
                           "watts": wh * 3600 / secs if secs else None, "cover": min(1.0, (secs or 0) / bucket),
                           "coins": m["coins"], "eur": m["eur"], "cost": m["cost"], "pool_hr": pool_hr})
        return {"range": [t0, int(now)], "bucket": bucket, "points": points}

    def daily(self, days: int, cfg: dict, now: float | None = None) -> list[dict]:
        """Une ligne par jour (heure locale), du plus récent au plus ancien."""
        now = time.time() if now is None else now
        with self.lock, self._db() as db:
            rows = db.execute("SELECT date(ts, 'unixepoch', 'localtime') AS d, SUM(n), SUM(hs_sum), SUM(secs), "
                              "SUM(wh), SUM(coins) FROM minutes WHERE ts >= ? GROUP BY d ORDER BY d DESC",
                              (int(now - days * 86400),)).fetchall()
        return [{"day": d, "hours": (secs or 0) / 3600, "hs_avg": hs / n if n else None,
                 **self._money(coins or 0, wh or 0, cfg)} for d, n, hs, secs, wh, coins in rows]

    def totals(self, cfg: dict, now: float | None = None) -> dict:
        """Gains espérés et électricité : aujourd'hui (depuis minuit, heure locale) et depuis le début."""
        now = time.time() if now is None else now
        lt = time.localtime(now)
        midnight = int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)))
        out = {}
        with self.lock, self._db() as db:
            for key, since in (("today", midnight), ("total", 0)):
                secs, wh, coins, first = db.execute("SELECT SUM(secs), SUM(wh), SUM(coins), MIN(ts) FROM minutes "
                                                    "WHERE ts >= ?", (since,)).fetchone()
                out[key] = {"hours": (secs or 0) / 3600, "since": first, **self._money(coins or 0, wh or 0, cfg)}
            h1 = db.execute("SELECT SUM(hs_sum) / SUM(n) FROM minutes WHERE ts >= ?", (int(now - 3600),)).fetchone()[0]
            h24 = db.execute("SELECT SUM(hs_sum) / SUM(n), MAX(hs_max) FROM minutes WHERE ts >= ?",
                             (int(now - 86400),)).fetchone()
            rec = db.execute("SELECT MAX(hs_max) FROM minutes").fetchone()[0]
            spark = db.execute("SELECT ts, hs_sum / n FROM minutes WHERE ts >= ? ORDER BY ts",
                               (int(now - 3600),)).fetchall()
        out["hashrate"] = {"avg_1h": h1, "avg_24h": h24[0], "peak_24h": h24[1], "record": rec,
                           "spark": [{"t": t, "hr": v} for t, v in spark][-60:]}
        return out


# ======================== COCKPIT ========================
class Cockpit:
    def __init__(self, data_dir: Path, pool_api: PoolApi | None = None, cpu: dict | None = None,
                 system: SystemStats | None = None):
        self.data_dir = data_dir
        self.config_path = data_dir / CONFIG_NAME
        self.config = load_config(self.config_path)
        self.token = secrets.token_urlsafe(32)
        self.miner = Miner(data_dir)
        self.pool = pool_api or PoolApi()
        self.history = History(data_dir / DB_NAME)
        self.cpu = cpu or detect_cpu()
        self.advice = recommend(self.cpu)
        self.lock = threading.Lock()
        self.live: dict | None = None
        self.system = system or SystemStats()
        self.sys_live: dict = {"cpu": None, "cores": [], "ram": None, "ram_total_gb": None, "temp": None,
                               **self.system.read()}   # première lecture : référence pour la charge CPU
        self._last_sample: float | None = None
        self.message: str = ""
        self.install_state: dict = {"busy": False, "error": None, "done": None}
        self.stop_event = threading.Event()
        self.allow_shutdown = True

    # ---------- réglages ----------
    def threads(self) -> int:
        return int(self.config.get("threads") or 0) or self.advice["threads"]

    def public_config(self) -> dict:
        return dict(self.config)

    def update_config(self, data: Any) -> tuple[int, dict]:
        try:
            with self.lock:
                cfg = validate_config(data, self.config)
                save_config(self.config_path, cfg)
                self.config = cfg
        except ConfigError as e:
            return 400, {"error": str(e)}
        except OSError as e:
            return 500, {"error": f"Enregistrement impossible : {e}"}
        restart = self.miner.running()
        return 200, {"config": self.public_config(), "restart_needed": restart}

    # ---------- mineur ----------
    def start_miner(self) -> tuple[int, dict]:
        try:
            return 200, {"message": self.miner.start(self.config, self.threads(), bool(self.cpu.get("wsl")))}
        except MinerError as e:
            return 400, {"error": str(e)}

    def stop_miner(self) -> tuple[int, dict]:
        return 200, {"message": self.miner.stop()}

    def pause_miner(self, resume: bool = False) -> tuple[int, dict]:
        if not self.miner.running():
            return 409, {"error": "Le mineur est arrêté."}
        if not self.miner.rpc("resume" if resume else "pause"):
            return 502, {"error": "Le mineur ne répond pas (redémarrez-le pour activer la pause)."}
        return 200, {"message": "Minage repris." if resume else "Minage en pause (le mineur reste lancé)."}

    def restart_miner(self) -> tuple[int, dict]:
        self.miner.stop()
        return self.start_miner()

    def install(self) -> tuple[int, dict]:
        with self.lock:
            if self.install_state["busy"]:
                return 409, {"error": "Installation déjà en cours."}
            if self.miner.running() and not self.config.get("miner_path"):
                return 409, {"error": "Arrêtez le mineur avant de le réinstaller."}
            self.install_state = {"busy": True, "error": None, "done": None}

        def work():
            try:
                done = install_miner(self.miner.install_dir)
                self.install_state = {"busy": False, "error": None, "done": done}
            except (MinerError, OSError) as e:
                self.install_state = {"busy": False, "error": str(e), "done": None}

        threading.Thread(target=work, daemon=True).start()
        return 202, {"message": "Téléchargement du mineur…"}

    def defender_exclusion(self) -> tuple[int, dict]:
        try:
            return 200, {"message": add_defender_exclusion(self.miner.install_dir, self.cpu.get("platform", ""))}
        except MinerError as e:
            return 400, {"error": str(e)}

    def apply_threads(self, data: Any) -> tuple[int, dict]:
        t = (data or {}).get("threads", self.advice["threads"]) if isinstance(data, dict) else self.advice["threads"]
        status, out = self.update_config({"threads": t})
        if status == 200 and out.get("restart_needed"):
            status, res = self.restart_miner()
            out["message"] = res.get("message") or res.get("error")
            if status != 200:
                return status, {"error": res.get("error")}
        return status, out

    # ---------- échantillonnage ----------
    def sample(self, now: float | None = None) -> None:
        """Lecture toutes les 5 s : mineur et système ; les secondes de minage s'ajoutent à la minute en cours."""
        now = time.time() if now is None else now
        live = parse_summary(self.miner.summary()) if self.miner.running() else None
        sys_live = self.system.read()
        with self.lock:
            self.live = live
            self.sys_live = sys_live
        prev, self._last_sample = self._last_sample, now
        hs = (live or {}).get("hr10s") or (live or {}).get("hr60s")
        if not (live and hs and not live.get("paused")) or prev is None or not 0 < now - prev <= MAX_GAP_S:
            return
        dt = now - prev
        watts, _ = power_watts(self.config, sys_live.get("cpu"))
        stats = (self.pool.cache.get("/stats") or (0, None))[1]
        eco = economics(hs, stats, self.config)
        coins = float(eco["zmr_day"]) * dt / 86400 if eco["zmr_day"] else 0.0
        pool_hr = None
        addr = self.config.get("address")
        if addr:
            hit = self.pool.cache.get("/miner/" + urllib.parse.quote(addr, safe=""))
            if hit and hit[1]:
                pool_hr = hit[1].get("hashrate")
        self.history.add(now, hs, sys_live.get("cpu"), sys_live.get("temp"), dt, watts * dt / 3600, coins, pool_hr)

    def run_sampler(self) -> None:
        last_purge = 0.0
        while not self.stop_event.wait(SAMPLE_S):
            try:
                self.sample()
                if time.time() - last_purge > 3600:
                    self.history.purge(time.time())
                    last_purge = time.time()
            except Exception as e:  # le fil d'échantillonnage ne doit jamais mourir
                print(f"échantillonnage : {e}", file=sys.stderr)

    # ---------- état ----------
    def state(self) -> dict:
        cfg = self.config
        stats, stats_err, stats_ts = self.pool.stats()
        units = Decimal(stats["units"]) if stats else ZATOSHI
        account, account_err, account_ts = (None, None, None)
        if cfg.get("address"):
            account, account_err, account_ts = self.pool.miner(cfg["address"], units)
        running = self.miner.running()
        live = self.live if running else None
        hr = (live or {}).get("hr60s") or (live or {}).get("hr10s") or (account or {}).get("hashrate")
        binary = self.miner.binary(cfg)
        uses_official = any(p["host"] == OFFICIAL_HOST and p.get("enabled", True) for p in cfg["pools"])
        sysl = dict(self.sys_live)
        watts, max_watts = power_watts(cfg, sysl.get("cpu") if running else 0)
        hp = self.cpu.get("hugepages") or {}
        if self.cpu.get("platform", "").startswith("linux"):
            try:
                hp = read_hugepages(Path("/proc/meminfo").read_text(encoding="utf-8"))
            except OSError:
                pass
        sysl.update({"watts": watts, "max_watts": max_watts, "hp_total": hp.get("total"),
                     "hp_used": (hp["total"] - hp["free"]) if hp.get("total") is not None and hp.get("free") is not None
                     else None, "hp_needed": HUGEPAGES_BASE + self.threads()})
        return {
            "version": __version__,
            "config": self.public_config(),
            "cpu": self.cpu,
            "advice": self.advice,
            "threads": self.threads(),
            "miner": {"installed": bool(binary), "path": str(binary) if binary else "", "running": running,
                      "release": MINER_RELEASE, "live": live, "install": self.install_state,
                      "config_file": str(self.miner.config_file), "log_file": str(self.miner.log_file),
                      "install_dir": str(self.miner.install_dir),
                      # installé par le cockpit puis disparu : quarantaine antivirus probable
                      "vanished": not binary and not cfg.get("miner_path") and (
                          bool(self.install_state.get("done")) or self.miner.leftovers()),
                      "windows": self.cpu.get("platform") == "win32", "antivirus_doc": ANTIVIRUS_DOC},
            "pool": {"official": uses_official, "stats": stats, "stats_error": stats_err, "stats_ts": stats_ts,
                     "account": account, "account_error": account_err, "account_ts": account_ts,
                     "worker": cfg.get("worker", "")},
            "economics": economics(hr, stats, cfg, watts if running else 0),
            "system": sysl,
            "gains": self.history.totals(cfg),
            "now": time.time(),
        }

    def log(self) -> dict:
        return {"lines": tail_lines(self.miner.log_file, 120) or tail_lines(self.miner.launch_log, 40)}


# ======================== SERVEUR HTTP ========================
def host_header_ok(value: str, port: int) -> bool:
    """Host accepté : localhost ou une IP littérale sur le port du serveur (anti DNS rebinding)."""
    v = (value or "").strip().lower()
    if v.startswith("["):
        return False
    host, _, p = v.rpartition(":") if ":" in v else (v, "", "80")
    if not p.isdigit() or int(p) != port:
        return False
    if host == "localhost":
        return True
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "zmr-cockpit"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    cockpit: Cockpit
    verbose = False

    def log_message(self, fmt, *args):
        if self.verbose:
            super().log_message(fmt, *args)

    def _send(self, status: int, body: bytes, ctype: str, cache: str = "no-store") -> None:
        self.send_response(status)
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        if status >= 400 and self.command in ("POST", "PUT"):
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, obj: dict) -> None:
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, status: int, msg: str) -> None:
        self._json(status, {"error": msg})

    def _host_ok(self) -> bool:
        if host_header_ok(self.headers.get("Host", ""), self.server.server_address[1]):
            return True
        self._error(403, "En-tête Host refusé : ouvrez le cockpit par 127.0.0.1 ou localhost.")
        return False

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None or origin == f"http://{self.headers.get('Host', '')}":
            return True
        self._error(403, "Origine refusée.")
        return False

    def _token_ok(self) -> bool:
        if secrets.compare_digest(self.headers.get("X-Cockpit-Token", ""), self.cockpit.token):
            return True
        self._error(403, "Jeton absent ou invalide : rechargez la page du cockpit.")
        return False

    def _read_json(self) -> tuple[bool, Any]:
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            self._error(415, "Content-Type application/json attendu.")
            return False, None
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 <= length <= MAX_BODY:
            if 0 < length <= MAX_DRAIN:
                self.rfile.read(length)
            self._error(413, "Corps de requête trop grand.")
            return False, None
        raw = self.rfile.read(length) if length else b""
        try:
            return True, json.loads(raw or b"{}")
        except ValueError:
            self._error(400, "Corps JSON invalide.")
            return False, None

    def do_GET(self):  # noqa: N802
        if not self._host_ok():
            return
        path, _, query = self.path.partition("?")
        if path in ("/", "/index.html"):
            return self._serve_index()
        if path.startswith("/static/"):
            return self._serve_static(path[len("/static/"):])
        if path.startswith("/api/"):
            if not self._token_ok():
                return
            c = self.cockpit
            if path == "/api/state":
                return self._json(200, c.state())
            if path == "/api/log":
                return self._json(200, c.log())
            q = dict(urllib.parse.parse_qsl(query))
            if path == "/api/history":
                try:
                    return self._json(200, c.history.series(q.get("period", "24h"), c.config))
                except ConfigError as e:
                    return self._error(400, str(e))
            if path == "/api/daily":
                days = int(q["days"]) if q.get("days", "").isdigit() else 60
                return self._json(200, {"rows": c.history.daily(max(1, min(days, HISTORY_DAYS)), c.config)})
        self._error(404, "Introuvable.")

    do_HEAD = do_GET

    def do_POST(self):  # noqa: N802
        self._write("POST")

    def do_PUT(self):  # noqa: N802
        self._write("PUT")

    def do_OPTIONS(self):  # noqa: N802
        self._error(405, "Méthode non autorisée.")

    def _write(self, method: str) -> None:
        if not (self._host_ok() and self._origin_ok() and self._token_ok()):
            return
        ok, data = self._read_json()
        if not ok:
            return
        c = self.cockpit
        path = self.path.split("?", 1)[0]
        routes = {
            ("PUT", "/api/config"): lambda: c.update_config(data),
            ("POST", "/api/miner/start"): c.start_miner,
            ("POST", "/api/miner/stop"): c.stop_miner,
            ("POST", "/api/miner/restart"): c.restart_miner,
            ("POST", "/api/miner/pause"): c.pause_miner,
            ("POST", "/api/miner/resume"): lambda: c.pause_miner(resume=True),
            ("POST", "/api/miner/install"): c.install,
            ("POST", "/api/miner/defender-exclusion"): c.defender_exclusion,
            ("POST", "/api/optimize"): lambda: c.apply_threads(data),
        }
        if (method, path) == ("POST", "/api/shutdown"):
            if not c.allow_shutdown:
                return self._error(403, "Arrêt depuis la page désactivé.")
            self._json(200, {"stopping": True})
            c.stop_event.set()
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        route = routes.get((method, path))
        if not route:
            return self._error(404, "Introuvable.")
        status, out = route()
        self._json(status, out)

    def _serve_index(self):
        try:
            html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        except OSError:
            return self._error(500, "index.html introuvable.")
        self._send(200, html.replace(TOKEN_PLACEHOLDER, self.cockpit.token).encode("utf-8"), CONTENT_TYPES[".html"])

    def _serve_static(self, rel: str):
        if not rel or rel.startswith("/") or "\\" in rel or "\x00" in rel:
            return self._error(404, "Introuvable.")
        target = (STATIC_DIR / rel).resolve()
        ctype = CONTENT_TYPES.get(target.suffix.lower())
        if STATIC_DIR not in target.parents or not ctype or not target.is_file() or target.name == "index.html":
            return self._error(404, "Introuvable.")
        self._send(200, target.read_bytes(), ctype, cache="no-cache")


class CockpitServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"
    daemon_threads = True

    def server_bind(self):
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(cockpit: Cockpit, host: str, port: int, verbose: bool = False) -> CockpitServer:
    handler = type("CockpitHandler", (Handler,), {"cockpit": cockpit, "verbose": verbose})
    return CockpitServer((host, port), handler)


def open_browser(url: str) -> None:
    try:
        if sys.platform.startswith("linux") and shutil.which("xdg-open") and not is_wsl():
            subprocess.Popen(["xdg-open", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,  # noqa: S603,S607
                             stderr=subprocess.DEVNULL, start_new_session=True)
            return
        if is_wsl() and shutil.which("cmd.exe"):
            subprocess.Popen(["cmd.exe", "/c", "start", url], stdin=subprocess.DEVNULL,  # noqa: S603,S607
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        webbrowser.open(url)
    except Exception:  # noqa: S110 — le navigateur est un confort, l'adresse est affichée
        pass


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="zmr_cockpit.py", description="Cockpit local de minage Zecnero (ZMR).")
    p.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"port de la page (défaut {DEFAULT_PORT})")
    p.add_argument("--data", type=Path, default=APP_DIR,
                   help="dossier de config.json, de l'historique et du mineur (défaut : à côté du script)")
    p.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur")
    p.add_argument("--verbose", action="store_true", help="journal des requêtes HTTP")
    p.add_argument("--version", action="version", version=f"zmr-cockpit {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    if sys.version_info[:2] < MIN_PYTHON:
        print("Python 3.10 ou plus récent est nécessaire.", file=sys.stderr)
        return 1
    args = build_parser().parse_args(argv)
    args.data.mkdir(parents=True, exist_ok=True)
    try:
        cockpit = Cockpit(args.data)
    except ConfigError as e:
        print(f"Configuration : {e}", file=sys.stderr)
        return 1
    try:
        server = make_server(cockpit, DEFAULT_HOST, args.port, args.verbose)
    except OSError as e:
        print(f"Port {args.port} indisponible ({e}). Le cockpit tourne peut-être déjà : "
              f"ouvrez http://127.0.0.1:{args.port}/", file=sys.stderr)
        return 1
    threading.Thread(target=cockpit.run_sampler, daemon=True).start()
    url = f"http://127.0.0.1:{args.port}/"
    print(f"zmr-cockpit {__version__} sur {url} (Ctrl+C pour arrêter ; le mineur continue de tourner).")
    if cockpit.config.get("autostart") and cockpit.config.get("address") and not cockpit.miner.running():
        status, out = cockpit.start_miner()
        print(out.get("message") or out.get("error"))
    if not args.no_browser:
        open_browser(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        cockpit.stop_event.set()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
