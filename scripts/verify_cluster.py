"""Record a hand-verified cluster in data/verified_clusters.json (re-checked by diff_snapshots.py --verified).

  uv run python scripts/verify_cluster.py SNAPSHOT.json --district 86 --pid 2061-1 \
      --reviewer "Name" --notes "Checked HPD registrations and ACRIS; all 3 buildings same owner"

Copies the cluster's buildings, rank and score from the snapshot, so the entry says exactly what was
reviewed. Re-recording replaces any entry in that district sharing a building with the cluster (ids are
reassigned when the graph is rebuilt, so entries are matched by buildings). --remove deletes it.
Older (format 1) snapshots hold one set of clusters per percentile cut: pass --cut 10, 25 or 50 for those.
"""
import argparse, datetime, json, sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent.parent / "data" / "verified_clusters.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("snapshot")
    ap.add_argument("--district", type=int, required=True)
    ap.add_argument("--cut", type=int, help="format-1 snapshots only: the cut as in the snapshot (10, 25 or 50)")
    ap.add_argument("--pid", required=True)
    ap.add_argument("--reviewer", default="")
    ap.add_argument("--notes", default="")
    ap.add_argument("--file", default=str(DEFAULT))
    ap.add_argument("--remove", action="store_true")
    a = ap.parse_args()

    path = Path(a.file)
    entries = json.loads(path.read_text()) if path.is_file() else []
    snap = json.load(open(a.snapshot))
    d = snap["districts"].get(str(a.district), {})
    if snap.get("format", 1) < 2:
        if a.cut is None and not a.remove:
            sys.exit("This is a format-1 snapshot: pass --cut 10, 25 or 50")
        d = d.get(str(a.cut), {})
    c = d.get(a.pid)
    if c is None and not a.remove:
        sys.exit(f"No cluster {a.pid} in AD{a.district} in {a.snapshot}")

    def same_cluster(e):
        if e["district"] != a.district:
            return False
        return bool(set(e["bbls"]) & set(c["bbls"])) if c else e["pid"] == a.pid

    entries = [e for e in entries if not same_cluster(e)]
    if not a.remove:
        e = {"district": a.district, "pid": a.pid, "bbls": c["bbls"],
             "reviewer": a.reviewer, "date": datetime.date.today().isoformat(),
             "notes": a.notes, "snapshot": snap.get("generated"), "label": snap.get("label")}
        if snap.get("format", 1) >= 2:
            e.update(rank=c.get("rank"), score=c.get("score"), building_cut=snap["params"].get("cut"))
        else:
            e["cut"] = a.cut
        entries.append(e)
    entries.sort(key=lambda e: (e["district"], e["pid"]))
    path.write_text(json.dumps(entries, indent=1) + "\n")
    print(f"{path}: {len(entries)} verified clusters")


if __name__ == "__main__":
    main()
