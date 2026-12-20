"""stdlib HTTP server, bound to 127.0.0.1 only. Rejects non-local Host headers; saves will be POST-only."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import data, matching, records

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
    def __init__(self, snapshot_path, district, fixture_path=data.DEFAULT_FIXTURE, open_data=True, verified_path=records.VERIFIED, live=None):
        self.live = live            # a live.Live, or None for snapshot-only
        self.snapshot_path, self.verified_path = snapshot_path, verified_path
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
        if d:
            entries = records.read_entries(self.verified_path)
            d["verified"] = records.find_entry(entries, self.district, c["bbls"])
            st = matching.statuses(entries, data.district_clusters(self.snap, self.district), self.district)[0].get(pid, {})
            if st.get("status") == matching.RECHECK:
                d["recheck"] = {k: st[k] for k in ("added", "dropped", "reviewer", "date", "snapshot")}
        return d

    def live_detail(self, pid):
        """Live lookups for one cluster, or {'enabled': False}. Never raises."""
        c = next((x for x in data.district_clusters(self.snap, self.district) if x["pid"] == pid), None)
        if c is None:
            return None
        if self.live is None:
            return {"enabled": False}
        from . import live as live_mod
        ours = {b: {"units": l["units"], "open_c": l["openc"]} for b in c["bbls"]
                for l in [self.fixture.lots.get(b)] if l} if self.fixture else {}
        try:
            d = live_mod.cluster_live(self.live, c, ours, self.snap.get("data_through"))
        except Exception as e:                      # defensive: a live bug must not break the page
            return {"enabled": True, "postgres": {"ok": False, "reason": f"live lookup failed ({type(e).__name__})"},
                    "neo4j": {"ok": False, "reason": f"live lookup failed ({type(e).__name__})"}, "buildings": {}}
        d["enabled"] = True
        d["snapshot_through"] = self.snap.get("data_through")
        return d

    def save(self, payload):
        pid = str(payload.get("pid") or "")
        d = self.cluster(pid)
        labels = {b["bbl"]: b.get("address") or b["bbl"] for b in (d or {}).get("buildings", [])}
        e = records.save(self.verified_path, self.snapshot_path, self.snap, self.district, pid, payload, labels)
        return {"saved": e}

    def remove(self, payload):
        records.remove(self.verified_path, self.snapshot_path, self.snap, self.district, str(payload.get("pid") or ""))
        return {"removed": True}

    def recheck(self):
        return matching.verified_report(records.read_entries(self.verified_path), self.snap, self.district)

    def clusters(self):
        payload = data.list_payload(self.snap, self.district, self.rate, self.rate_note, self.fixture)
        return matching.annotate(payload, records.read_entries(self.verified_path),
                                 data.district_clusters(self.snap, self.district), self.district)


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
            if path == "/api/recheck":
                return self._json(app.recheck())
            if path == "/api/live":
                d = app.live_detail((parse_qs(u.query).get("pid") or [""])[0])
                return self._json(d) if d else self._json({"error": "no such cluster"}, 404)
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
            if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                return self._json({"error": "JSON only"}, 415)
            origin = self.headers.get("Origin")
            if origin and not host_ok(urlparse(origin).netloc):
                return self._json({"error": "cross-origin request rejected"}, 403)
            path = urlparse(self.path).path
            if path not in ("/api/save", "/api/remove"):
                return self._json({"error": "not found"}, 404)
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 200_000:
                    return self._json({"error": "request too large"}, 413)
                payload = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(payload, dict):
                    raise ValueError
            except ValueError:
                return self._json({"error": "bad JSON"}, 400)
            try:
                return self._json(app.save(payload) if path == "/api/save" else app.remove(payload))
            except records.SaveError as e:
                return self._json({"error": str(e)}, 400)
            except Exception as e:                     # the file may be unwritable, the snapshot unreadable
                return self._json({"error": f"could not write the record ({type(e).__name__})"}, 500)

    return Handler


def make_server(app, port=8086):
    return ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
