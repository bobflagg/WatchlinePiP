"""Compare two cluster snapshots written by `map.py --snapshot`.

  uv run python scripts/diff_snapshots.py OLD.json NEW.json [--district 86] [--verified data/verified_clusters.json]

For each district: portfolios (clusters) that appeared, disappeared, or changed buildings, and (when both
snapshots have ranks) rank changes, including portfolios entering or leaving the top 10 and top 20.
A portfolio is identified by its graph portfolioId, so if the portfolio pipeline renumbers or
re-splits portfolios, a cluster can show as removed + added; the "moved" lines match such pairs by
shared buildings.

Snapshot formats: format 2 (current) stores {district: {pid: {rank, score, bbls, ...}}}. Older snapshots
stored one set of clusters per percentile cut ({district: {cut: {pid: ...}}}); for those, --old-cut picks
the cut to compare (default 50, the building cut format 2 uses by default).

--verified is a JSON list of {"district", "pid", "bbls", "reviewer", "date", ...} for hand-checked
clusters; any whose buildings differ in NEW are flagged, with the portfolio's current rank.
"""
import argparse, json, sys

TOPS = (10, 20)


def load(p):
    return json.load(open(p))


def clusters(snap, ad, cut):
    """{pid: entry} for one district, whichever format the snapshot is in."""
    d = snap["districts"].get(ad, {})
    if snap.get("format", 1) >= 2:
        return d
    return d.get(str(cut), {})


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 0.0


def rank_text(e):
    return f"#{e['rank']}" if e and "rank" in e else "unranked"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("old"); ap.add_argument("new")
    ap.add_argument("--district", help="comma-separated district numbers (default: all in both)")
    ap.add_argument("--old-cut", dest="old_cut", default="50",
                    help="for a format-1 snapshot, which cut (10, 25 or 50) to compare (default 50)")
    ap.add_argument("--verified", help="JSON list of hand-verified clusters to re-check")
    args = ap.parse_args()
    old, new = load(args.old), load(args.new)

    for tag, path, s in (("OLD", args.old, old), ("NEW", args.new, new)):
        fmt = s.get("format", 1)
        print(f"{tag} {path}: {s.get('generated')} rev {s.get('code_rev')} data thru {s.get('data_through')} "
              f"format {fmt}{' (cut ' + args.old_cut + ')' if fmt < 2 else ''} {s.get('label') or ''}")
    if old["params"] != new["params"]:
        print("PARAMS DIFFER:", {k: (old["params"].get(k), new["params"].get(k))
                                 for k in set(old["params"]) | set(new["params"])
                                 if old["params"].get(k) != new["params"].get(k)})

    wanted = args.district.split(",") if args.district else sorted(set(old["districts"]) & set(new["districts"]), key=int)
    totals = dict(added=0, removed=0, changed=0, same=0, reranked=0)
    for ad in wanted:
        if ad not in old["districts"] or ad not in new["districts"]:
            print(f"AD{ad}: not in both snapshots"); continue
        o, n = clusters(old, ad, args.old_cut), clusters(new, ad, args.old_cut)
        lines = []
        gone, came = sorted(set(o) - set(n)), sorted(set(n) - set(o))
        for pid in sorted(set(o) & set(n), key=lambda p: n[p].get("rank", 0)):
            a, b = set(o[pid]["bbls"]), set(n[pid]["bbls"])
            if a != b:
                totals["changed"] += 1
                lines.append(f"  CHANGED {pid}: +{len(b - a)} -{len(a - b)} buildings ({len(a)} -> {len(b)})"
                             + (f"  added {sorted(b - a)}" if b - a else "") + (f"  dropped {sorted(a - b)}" if a - b else ""))
            else:
                totals["same"] += 1
            ro, rn = o[pid].get("rank"), n[pid].get("rank")
            if ro is not None and rn is not None and ro != rn:
                totals["reranked"] += 1
                moves = [f"{'entered' if rn <= t else 'left'} top {t}" for t in TOPS if (ro <= t) != (rn <= t)]
                lines.append(f"  RANK {pid}: #{ro} -> #{rn}" + (f" ({', '.join(moves)})" if moves else ""))
        moved = set()
        for g in gone:
            best = max(came, key=lambda c: jaccard(o[g]["bbls"], n[c]["bbls"]), default=None)
            if best and jaccard(o[g]["bbls"], n[best]["bbls"]) > 0:
                moved.add((g, best))
                lines.append(f"  MOVED {g} -> {best} ({rank_text(n[best])}): "
                             f"{jaccard(o[g]['bbls'], n[best]['bbls']):.0%} same buildings")
        m_old, m_new = {g for g, _ in moved}, {c for _, c in moved}
        for pid in gone:
            if pid not in m_old:
                totals["removed"] += 1
                lines.append(f"  REMOVED {pid} ({rank_text(o[pid])}, {len(o[pid]['bbls'])} buildings)")
        for pid in came:
            if pid not in m_new:
                totals["added"] += 1
                lines.append(f"  ADDED {pid} ({rank_text(n[pid])}, {len(n[pid]['bbls'])} buildings)")
        if lines:
            print(f"AD{ad}"); print("\n".join(lines))
    print(f"\nSummary: {totals['same']} same buildings, {totals['changed']} changed, "
          f"{totals['added']} added, {totals['removed']} removed, {totals['reranked']} re-ranked "
          "(moved pairs counted separately above)")

    if args.verified:
        bad = 0
        for v in load(args.verified):
            cur = clusters(new, str(v["district"]), v.get("cut", args.old_cut)).get(v["pid"])
            if cur is None or cur["bbls"] != sorted(v["bbls"]):
                bad += 1
                print(f"VERIFIED CLUSTER CHANGED: AD{v['district']} {v['pid']} "
                      f"(checked {v.get('date')} by {v.get('reviewer')}): now "
                      f"{'absent' if cur is None else str(len(cur['bbls'])) + ' buildings, ' + rank_text(cur)}"
                      + (f"; was {len(v['bbls'])} buildings" if cur is not None else ""))
            else:
                print(f"verified cluster unchanged: AD{v['district']} {v['pid']} {rank_text(cur)}")
        print(f"{bad} verified clusters need re-checking")
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
