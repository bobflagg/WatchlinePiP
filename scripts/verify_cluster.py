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


class VerifyError(Exception):
    """A problem the caller should report (unknown cluster, format-1 snapshot without --cut)."""


def record(path, snapshot, district, pid, reviewer="", notes="", cut=None, remove=False):
    """Add (or with remove=True delete) the entry for one cluster in `path`; returns the number of entries.

    Importable so verify_app writes exactly what the CLI writes. Re-recording replaces any entry in the
    district that shares a building with the cluster."""
    path = Path(path)
    entries = json.loads(path.read_text()) if path.is_file() else []
    with open(snapshot) as f:
        snap = json.load(f)
    d = snap["districts"].get(str(district), {})
    if snap.get("format", 1) < 2:
        if cut is None and not remove:
            raise VerifyError("This is a format-1 snapshot: pass --cut 10, 25 or 50")
        d = d.get(str(cut), {})
    c = d.get(pid)
    if c is None and not remove:
        raise VerifyError(f"No cluster {pid} in AD{district} in {snapshot}")

    def same_cluster(e):
        if e["district"] != district:
            return False
        return bool(set(e["bbls"]) & set(c["bbls"])) if c else e["pid"] == pid

    entries = [e for e in entries if not same_cluster(e)]
    if not remove:
        e = {"district": district, "pid": pid, "bbls": c["bbls"],
             "reviewer": reviewer, "date": datetime.date.today().isoformat(),
             "notes": notes, "snapshot": snap.get("generated"), "label": snap.get("label")}
        if snap.get("format", 1) >= 2:
            e.update(rank=c.get("rank"), score=c.get("score"), building_cut=snap["params"].get("cut"))
        else:
            e["cut"] = cut
        entries.append(e)
    entries.sort(key=lambda e: (e["district"], e["pid"]))
    path.write_text(json.dumps(entries, indent=1) + "\n")
    return len(entries)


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
    try:
        n = record(a.file, a.snapshot, a.district, a.pid, a.reviewer, a.notes, a.cut, a.remove)
    except VerifyError as e:
        sys.exit(str(e))
    print(f"{a.file}: {n} verified clusters")


if __name__ == "__main__":
    main()
