"""Match verified records to the clusters of a snapshot by their buildings (BBLs), never by portfolio id.

The pairing is scripts/diff_snapshots.py's own `match` (largest overlap first, one to one), loaded from
that script so the app and the CLI cannot disagree. Offline: needs only the snapshot and the records."""
import importlib.util

from . import data

_ds = None


def diff_snapshots():
    global _ds
    if _ds is None:
        spec = importlib.util.spec_from_file_location("watchline_diff_snapshots", data.ROOT / "scripts" / "diff_snapshots.py")
        _ds = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_ds)
    return _ds


def match_records(entries, clusters, district):
    """Pair a district's verified records with the current clusters.

    `entries` are records from data/verified_clusters.json; `clusters` are district_clusters() dicts.
    Returns (matched, unmatched):
      matched   {current pid: {"entry", "changed", "added", "dropped", "overlap", "rank_then", "rank_now"}}
                `added` / `dropped` are BBLs the cluster gained / lost since the record; `changed` means either.
      unmatched records of this district with no current cluster sharing a building (cluster gone or merged away).
    Records of other districts are ignored. A cluster is paired with at most one record."""
    ds = diff_snapshots()
    mine = [e for e in entries if int(e.get("district", -1)) == int(district)]
    old = {str(i): {"bbls": e["bbls"]} for i, e in enumerate(mine)}
    new = {c["pid"]: {"bbls": c["bbls"]} for c in clusters}
    pairs = ds.match(old, new)
    by_pid = {c["pid"]: c for c in clusters}
    matched = {}
    for key, pid in pairs.items():
        e, c = mine[int(key)], by_pid[pid]
        then, now = set(e["bbls"]), set(c["bbls"])
        matched[pid] = {"entry": e, "changed": then != now, "added": sorted(now - then), "dropped": sorted(then - now),
                        "overlap": ds.jaccard(then, now), "rank_then": e.get("rank"), "rank_now": c.get("rank")}
    unmatched = [e for i, e in enumerate(mine) if str(i) not in pairs]
    return matched, unmatched


UNREVIEWED, VERIFIED, RECHECK = "unreviewed", "verified", "needs re-check"


def statuses(entries, clusters, district):
    """({current pid: status info}, unmatched records). Status is `unreviewed` (no record), `verified`
    (a record whose buildings are unchanged) or `needs re-check` (a record, but the cluster gained or lost buildings)."""
    matched, unmatched = match_records(entries, clusters, district)
    out = {}
    for c in clusters:
        m = matched.get(c["pid"])
        if m is None:
            out[c["pid"]] = {"status": UNREVIEWED}
            continue
        e = m["entry"]
        out[c["pid"]] = {"status": RECHECK if m["changed"] else VERIFIED, "reviewer": e.get("reviewer"), "date": e.get("date"),
                         "snapshot": e.get("snapshot"), "added": m["added"], "dropped": m["dropped"]}
    return out, unmatched


def annotate(payload, entries, clusters, district, top_n=data.TOP_N):
    """Add status to each row of data.list_payload(), plus counts for the top `top_n` and for all clusters, and
    verified records that no longer match any cluster."""
    st, unmatched = statuses(entries, clusters, district)

    def count(rows):
        return {k: sum(1 for r in rows if r["status"] == k) for k in (VERIFIED, RECHECK, UNREVIEWED)} | {"total": len(rows)}
    for row in payload["clusters"]:
        row.update(st[row["pid"]])
    payload["summary"] = {"top": {"n": top_n, **count([r for r in payload["clusters"] if r["rank"] <= top_n])},
                          "all": count(payload["clusters"])}
    payload["orphan_records"] = [{"pid": e.get("pid"), "reviewer": e.get("reviewer"), "date": e.get("date"), "buildings": len(e["bbls"])}
                                 for e in unmatched]
    return payload
