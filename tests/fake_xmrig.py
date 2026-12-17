"""Faux xmrig-zecnero pour les tests : lit --config, écrit le journal et sert /2/summary.
FAKE_CRASH=1 dans la config (« pass » de la première pool) simule un arrêt au démarrage."""

import http.server
import json
import sys
import time

cfg_path = sys.argv[sys.argv.index("--config") + 1]
cfg = json.load(open(cfg_path, encoding="utf-8"))
log = open(cfg["log-file"], "a", encoding="utf-8")
log.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}.000]  net      use pool {cfg['pools'][0]['url']}\n")
log.flush()
if cfg["pools"][0]["pass"] == "FAKE_CRASH":
    print("[2026-12-16 10:00:00.000]  config   unsupported algorithm", flush=True)
    sys.exit(2)

TOKEN = cfg["http"]["access-token"]
SUMMARY = {
    "version": "6.24.0", "algo": cfg["pools"][0]["algo"], "uptime": 120, "paused": False,
    "hugepages": [1172, 1172],
    "hashrate": {"total": [1820.5, 1801.2, 1790.0], "highest": 1850.0},
    "results": {"diff_current": 5000, "shares_good": 12, "shares_total": 12, "avg_time_ms": 9000,
                "best": [90000, 50000, 0]},
    "connection": {"pool": cfg["pools"][0]["url"], "tls": "TLSv1.3", "uptime": 110, "ping": 35, "failures": 0,
                   "accepted": 12, "rejected": 0, "diff": 5000, "algo": cfg["pools"][0]["algo"]},
    "cpu": {"brand": "Fake CPU", "msr": "none", "cores": 4, "threads": 8},   # comme XMRig 6 : un entier
}


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):  # noqa: N802
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            self.send_response(401)
            self.end_headers()
            return
        body = json.dumps(SUMMARY).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):  # noqa: N802 — JSON-RPC pause / resume
        n = int(self.headers.get("Content-Length") or 0)
        req = json.loads(self.rfile.read(n) or b"{}")
        allowed = self.headers.get("Authorization") == f"Bearer {TOKEN}" and not cfg["http"]["restricted"]
        if not allowed or self.path != "/json_rpc":
            self.send_response(403)
            self.end_headers()
            return
        SUMMARY["paused"] = req.get("method") == "pause"
        body = json.dumps({"id": req.get("id"), "jsonrpc": "2.0", "result": {"status": "OK"}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


http.server.HTTPServer(("127.0.0.1", cfg["http"]["port"]), H).serve_forever()
