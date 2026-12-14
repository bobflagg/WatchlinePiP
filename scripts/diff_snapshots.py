"""Compare two cluster snapshots written by `map.py --snapshot`.

  uv run python scripts/diff_snapshots.py OLD.json NEW.json [--district 86] [--verified data/verified_clusters.json]

For each district: portfolios (clusters) that appeared, disappeared, or changed buildings, and (when both
snapshots have ranks) rank changes, including portfolios entering or leaving the top 10 and top 20.
Portfolios are matched by their buildings, not by graph portfolioId: ids are running numbers that are
reassigned when the graph is rebuilt, so the same id can mean a different portfolio. Each old cluster is
paired with the new one sharing the most buildings (largest overlap first). A pair whose id differs is
shown as "old -> new"; a split or merge shows as added or removed, naming the portfolio it came from
or went into.

Snapshot formats: format 2 (current) stores {district: {pid: {rank, score, bbls, ...}}}. Older snapshots
stored one set of clusters per percentile cut ({district: {cut: {pid: ...}}}); for those, --old-cut picks
the cut to compare (default 50, the building cut format 2 uses by default).

--verified is a JSON list of {"district", "pid", "bbls", "reviewer", "date", ...} for hand-checked
clusters, also looked up by buildings; any whose buildings differ in NEW are flagged, with the
portfolio's current id and rank.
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


def match(o, n):
    """{old pid: new pid}, pairing clusters by shared buildings: largest overlap first, one to one.
    The id only breaks ties."""
    owners = {}
    for pid, e in n.items():
        for b in e["bbls"]:
            owners.setdefault(b, set()).add(pid)
    pairs = {(g, c) for g, e in o.items() for b in e["bbls"] for c in owners.get(b, ())}
    out, taken = {}, set()
    for g, c in sorted(pairs, key=lambda p: (-jaccard(o[p[0]]["bbls"], n[p[1]]["bbls"]), p[0] != p[1], p)):
        if g not in out and c not in taken:
            out[g] = c
            taken.add(c)
    return out


def closest(bbls, group, pid):
    """The id in group whose cluster overlaps bbls most (preferring pid on a tie), or None."""
    hits = [p for p in group if set(bbls) & set(group[p]["bbls"])]
    return max(hits, key=lambda p: (jaccard(bbls, group[p]["bbls"]), p == pid), default=None)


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
    totals = dict(added=0, removed=0, changed=0, same=0, reranked=0, renumbered=0)
    for ad in wanted:
        if ad not in old["districts"] or ad not in new["districts"]:
            print(f"AD{ad}: not in both snapshots"); continue
        o, n = clusters(old, ad, args.old_cut), clusters(new, ad, args.old_cut)
        lines = []
        pairs = match(o, n)
        for g, c in sorted(pairs.items(), key=lambda p: (n[p[1]].get("rank", 0), p[1])):
            a, b = set(o[g]["bbls"]), set(n[c]["bbls"])
            name = c if g == c else f"{g} -> {c}"
            totals["renumbered"] += g != c
            if a != b:
                totals["changed"] += 1
                lines.append(f"  CHANGED {name}: +{len(b - a)} -{len(a - b)} buildings ({len(a)} -> {len(b)})"
                             + (f"  added {sorted(b - a)}" if b - a else "") + (f"  dropped {sorted(a - b)}" if a - b else ""))
            else:
                totals["same"] += 1
                if g != c:
                    lines.append(f"  RENUMBERED {name} ({rank_text(n[c])}): same buildings")
            ro, rn = o[g].get("rank"), n[c].get("rank")
            if ro is not None and rn is not None and ro != rn:
                totals["reranked"] += 1
                moves = [f"{'entered' if rn <= t else 'left'} top {t}" for t in TOPS if (ro <= t) != (rn <= t)]
                lines.append(f"  RANK {name}: #{ro} -> #{rn}" + (f" ({', '.join(moves)})" if moves else ""))
        for g in sorted(set(o) - set(pairs)):
            totals["removed"] += 1
            into = closest(o[g]["bbls"], n, g)
            lines.append(f"  REMOVED {g} ({rank_text(o[g])}, {len(o[g]['bbls'])} buildings)"
                         + (f"; buildings now in {into}" if into else ""))
        for c in sorted(set(n) - set(pairs.values())):
            totals["added"] += 1
            came = closest(n[c]["bbls"], o, c)
            lines.append(f"  ADDED {c} ({rank_text(n[c])}, {len(n[c]['bbls'])} buildings)"
                         + (f"; buildings were in {came}" if came else ""))
        if lines:
            print(f"AD{ad}"); print("\n".join(lines))
    print(f"\nSummary: {totals['same']} same buildings, {totals['changed']} changed, "
          f"{totals['added']} added, {totals['removed']} removed, {totals['reranked']} re-ranked, "
          f"{totals['renumbered']} with a new id")

    if args.verified:
        bad = 0
        for v in load(args.verified):
            group = clusters(new, str(v["district"]), v.get("cut", args.old_cut))
            pid = closest(v["bbls"], group, v["pid"])
            cur = group.get(pid)
            name = v["pid"] if pid in (None, v["pid"]) else f"{v['pid']} (now {pid})"
            if cur is None or set(cur["bbls"]) != set(v["bbls"]):
                bad += 1
                print(f"VERIFIED CLUSTER CHANGED: AD{v['district']} {name} "
                      f"(checked {v.get('date')} by {v.get('reviewer')}): now "
                      f"{'absent' if cur is None else str(len(cur['bbls'])) + ' buildings, ' + rank_text(cur)}"
                      + (f"; was {len(v['bbls'])} buildings" if cur is not None else ""))
            else:
                print(f"verified cluster unchanged: AD{v['district']} {name} {rank_text(cur)}")
        print(f"{bad} verified clusters need re-checking")
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
