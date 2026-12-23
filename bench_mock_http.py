import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

repo = Path(__file__).resolve().parent
sys.path.insert(0, str(repo / "src"))
with tempfile.TemporaryDirectory(prefix="sportrun-mock-") as temp:
    root = Path(temp)
    (root / "config").mkdir()
    (root / "data").mkdir()
    (root / "work").mkdir()
    os.environ["SPORTRUN_ROOT"] = str(root)
    os.environ["SPORTRUN_DB_DIR"] = str(root / "data" / "db")
    shutil.copy2(repo / "data/sportrun_endpoints.json", root / "data/sportrun_endpoints.json")
    cfg = {
        "api": "http://127.0.0.1:1", "datakey": "synthetic-test-key",
        "openid": "oriSYNTHETIC000000000000001", "userid": "TEST01",
        "brand": "HUAWEI", "model": "NOH-AN00",
        "ua": "Mozilla/5.0 (Linux; Android 12; NOH-AN00) MicroMessenger MiniProgramEnv/android",
        "schoolId": "TEST", "campus_default": "test",
    }
    (root / "config/sportrun.json").write_text(json.dumps(cfg), encoding="utf-8")
    import requests
    from sportrun.api import SportRunAPI
    from sportrun import proxy_bridge

    class Handler(BaseHTTPRequestHandler):
        counts = {}
        def log_message(self, *args):
            pass
        def do_POST(self):
            path = urlsplit(self.path).path
            self.counts[path] = self.counts.get(path, 0) + 1
            body = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode())
            if path == "/f/api/getHome":
                fields = ("brand", "openid", "userid")
                if any(k not in body for k in (*fields, "sign")):
                    result, status = {"retcode": "BAD_FIELDS"}, 400
                else:
                    material = "&".join(k + "=" + body[k][0] for k in fields) + "&key=synthetic-test-key"
                    valid = hashlib.md5(material.encode()).hexdigest() == body["sign"][0]
                    result, status = ({"retcode": "000000"}, 200) if valid else ({"retcode": "BAD_SIGN"}, 400)
            elif path in ("/f/api/getPersonaldata", "/f/api/getTimeStatus"):
                result, status = {"retcode": "000000", "mock": True}, 200
            else:
                result, status = {"retcode": "NOT_FOUND"}, 404
            encoded = json.dumps(result).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:" + str(server.server_port)
    session = requests.Session()
    session.trust_env = False
    def local_transport(method, url, scope, **kwargs):
        parsed = urlsplit(url)
        if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or parsed.port != server.server_port:
            raise RuntimeError("Only the local mock server is permitted")
        return session.request(method, url, allow_redirects=False, **kwargs)
    proxy_bridge.request = local_transport
    try:
        client = SportRunAPI({"api": base})
        start = time.perf_counter()
        for _ in range(100):
            assert client.get_home()["retcode"] == "000000"
        for _ in range(25):
            assert client.get_personal()["mock"]
            assert client.get_time_status()["mock"]
        elapsed = time.perf_counter() - start
        assert client.invoke("not_an_endpoint")["error"].startswith("unknown endpoint")
        assert sum(Handler.counts.values()) == 150
        print(json.dumps({"requests": 150, "passed": 150, "unknown_endpoint": "pass"}, sort_keys=True))
        print("elapsed_seconds=" + str(round(elapsed, 4)), file=sys.stderr)
    finally:
        session.close()
        server.shutdown()
        server.server_close()
        thread.join()
