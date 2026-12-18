import argparse
from pathlib import Path

from . import data
from .server import App, make_server


def main():
    ap = argparse.ArgumentParser(prog="verify_app", description="Local cluster verification app (127.0.0.1 only).")
    ap.add_argument("--snapshot", default=str(data.DEFAULT_SNAPSHOT))
    ap.add_argument("--district", type=int, default=86)
    ap.add_argument("--port", type=int, default=8086)
    a = ap.parse_args()
    app = App(Path(a.snapshot), a.district)
    srv = make_server(app, a.port)
    print(f"verify_app: AD{a.district}, {a.snapshot}\nhttp://127.0.0.1:{a.port}/  (Ctrl-C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


main()
