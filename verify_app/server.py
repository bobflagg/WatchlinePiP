"""stdlib HTTP server, bound to 127.0.0.1 only. Rejects non-local Host headers; saves will be POST-only."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import data

STATIC = Path(__file__).resolve().parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]"}


def host_ok(header):
    """True for a local Host header (with or without port)."""
    if not header:
        return False
    host = header.rsplit(":", 1)[0] if not header.endswith("]") and ":" in header else header
    return host.lower() in LOCAL_HOSTS


class App:
    def __init__(self, snapshot_path, district, fixture_path=data.DEFAULT_FIXTURE, open_data=True):
        self.snap = data.load_snapshot(snapshot_path)
        self.district = district
        self.rate, self.rate_note = data.load_district_rate(fixture_path)
        self.fixture, self.fixture_err = data.load_fixture(fixture_path)
        self.open_data, self.hpd_ids, self.notes = open_data, {}, {}

    def cluster(self, pid):
        c = next((x for x in data.district_clusters(self.snap, self.district) if x["pid"] == pid), None)
        ids, note = {}, None
        if c and self.open_data:
            need = [b for b in c["bbls"] if b not in self.hpd_ids]
            if need:
                got, err = data.hpd_building_ids(need)
                if err:
                    self.notes[pid] = err
                else:
                    self.hpd_ids.update({b: got.get(b, []) for b in need})
            ids = {b: self.hpd_ids[b] for b in c["bbls"] if b in self.hpd_ids}
            note = self.notes.get(pid) if len(ids) < len(c["bbls"]) else None
        d = data.cluster_detail(self.snap, self.district, pid, self.fixture, self.rate, self.fixture_err, ids)
        if d and note:
            d["lookup_note"] = note
        return d

    def clusters(self):
        return data.list_payload(self.snap, self.district, self.rate, self.rate_note)


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass  # no request logging: keeps the console quiet and nothing sensitive in it

        def _send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj).encode(), "application/json")

        def do_GET(self):
            if not host_ok(self.headers.get("Host")):
                return self._json({"error": "non-local Host rejected"}, 403)
            u = urlparse(self.path)
            path = u.path
            if path == "/api/clusters":
                return self._json(app.clusters())
            if path == "/api/cluster":
                d = app.cluster((parse_qs(u.query).get("pid") or [""])[0])
                return self._json(d) if d else self._json({"error": "no such cluster"}, 404)
            name = "index.html" if path == "/" else path.lstrip("/")
            f = (STATIC / name).resolve()
            if STATIC not in f.parents or not f.is_file():
                return self._json({"error": "not found"}, 404)
            self._send(200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"))

        def do_POST(self):
            if not host_ok(self.headers.get("Host")):
                return self._json({"error": "non-local Host rejected"}, 403)
            self._json({"error": "not implemented"}, 404)

    return Handler


def make_server(app, port=8086):
    return ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
