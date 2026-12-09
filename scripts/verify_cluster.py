"""Record a hand-verified cluster in data/verified_clusters.json (re-checked by diff_snapshots.py --verified).

  uv run python scripts/verify_cluster.py SNAPSHOT.json --district 86 --cut 25 --pid 2061-1 \
      --reviewer "Name" --notes "Checked HPD registrations and ACRIS; all 3 buildings same owner"

Copies the cluster's buildings from the snapshot, so the entry says exactly what was reviewed.
Re-recording the same district/cut/pid replaces the old entry. --remove deletes it.
"""
import argparse, datetime, json, sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent.parent / "data" / "verified_clusters.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("snapshot")
    ap.add_argument("--district", type=int, required=True)
    ap.add_argument("--cut", type=int, required=True, help="tier as in the snapshot: 10, 25 or 50")
    ap.add_argument("--pid", required=True)
    ap.add_argument("--reviewer", default="")
    ap.add_argument("--notes", default="")
    ap.add_argument("--file", default=str(DEFAULT))
    ap.add_argument("--remove", action="store_true")
    a = ap.parse_args()

    path = Path(a.file)
    entries = json.loads(path.read_text()) if path.is_file() else []
    same = lambda e: (e["district"], e["cut"], e["pid"]) == (a.district, a.cut, a.pid)
    entries = [e for e in entries if not same(e)]
    if not a.remove:
        snap = json.load(open(a.snapshot))
        c = snap["districts"].get(str(a.district), {}).get(str(a.cut), {}).get(a.pid)
        if c is None:
            sys.exit(f"No cluster {a.pid} at top {a.cut}% in AD{a.district} in {a.snapshot}")
        entries.append({"district": a.district, "cut": a.cut, "pid": a.pid, "bbls": c["bbls"],
                        "reviewer": a.reviewer, "date": datetime.date.today().isoformat(),
                        "notes": a.notes, "snapshot": snap.get("generated"), "label": snap.get("label")})
    entries.sort(key=lambda e: (e["district"], e["cut"], e["pid"]))
    path.write_text(json.dumps(entries, indent=1) + "\n")
    print(f"{path}: {len(entries)} verified clusters")


if __name__ == "__main__":
    main()
