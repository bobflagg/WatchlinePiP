"""Compare two cluster snapshots written by `map.py --snapshot`.

  uv run python scripts/diff_snapshots.py OLD.json NEW.json [--district 86] [--verified data/verified_clusters.json]

For each district and cut: portfolios (clusters) that appeared, disappeared, or changed buildings.
A portfolio is identified by its graph portfolioId, so if the portfolio pipeline renumbers or
re-splits portfolios, a cluster can show as removed + added; the "moved" lines match such pairs by
shared buildings. --verified is a JSON list of {"district", "cut", "pid", "bbls", "reviewer", "date"}
for hand-checked clusters; any whose buildings differ in NEW are flagged.
"""
import argparse, json, sys


def load(p):
    return json.load(open(p))


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("old"); ap.add_argument("new")
    ap.add_argument("--district", help="comma-separated district numbers (default: all in both)")
    ap.add_argument("--verified", help="JSON list of hand-verified clusters to re-check")
    args = ap.parse_args()
    old, new = load(args.old), load(args.new)

    print(f"OLD {args.old}: {old.get('generated')} rev {old.get('code_rev')} data thru {old.get('data_through')} {old.get('label') or ''}")
    print(f"NEW {args.new}: {new.get('generated')} rev {new.get('code_rev')} data thru {new.get('data_through')} {new.get('label') or ''}")
    if old["params"] != new["params"]:
        print("PARAMS DIFFER:", {k: (old["params"].get(k), new["params"].get(k))
                                 for k in set(old["params"]) | set(new["params"])
                                 if old["params"].get(k) != new["params"].get(k)})

    wanted = args.district.split(",") if args.district else sorted(set(old["districts"]) & set(new["districts"]), key=int)
    totals = dict(added=0, removed=0, changed=0, same=0)
    for ad in wanted:
        if ad not in old["districts"] or ad not in new["districts"]:
            print(f"AD{ad}: not in both snapshots"); continue
        lines = []
        for cut in sorted(new["districts"][ad], key=int):
            o, n = old["districts"][ad].get(cut, {}), new["districts"][ad][cut]
            gone, came = sorted(set(o) - set(n)), sorted(set(n) - set(o))
            for pid in sorted(set(o) & set(n)):
                if o[pid]["bbls"] == n[pid]["bbls"]:
                    totals["same"] += 1; continue
                a, b = set(o[pid]["bbls"]), set(n[pid]["bbls"])
                totals["changed"] += 1
                lines.append(f"  top {cut}%  CHANGED {pid}: +{len(b - a)} -{len(a - b)} buildings ({len(a)} -> {len(b)})"
                             + (f"  added {sorted(b - a)}" if b - a else "") + (f"  dropped {sorted(a - b)}" if a - b else ""))
            moved = set()
            for g in gone:
                best = max(came, key=lambda c: jaccard(o[g]["bbls"], n[c]["bbls"]), default=None)
                if best and jaccard(o[g]["bbls"], n[best]["bbls"]) > 0:
                    moved.add((g, best))
                    lines.append(f"  top {cut}%  MOVED {g} -> {best}: {jaccard(o[g]['bbls'], n[best]['bbls']):.0%} same buildings")
            m_old, m_new = {g for g, _ in moved}, {c for _, c in moved}
            for pid in gone:
                if pid not in m_old:
                    totals["removed"] += 1
                    lines.append(f"  top {cut}%  REMOVED {pid} ({len(o[pid]['bbls'])} buildings)")
            for pid in came:
                if pid not in m_new:
                    totals["added"] += 1
                    lines.append(f"  top {cut}%  ADDED {pid} ({len(n[pid]['bbls'])} buildings)")
        if lines:
            print(f"AD{ad}"); print("\n".join(lines))
    print(f"\nSummary: {totals['same']} unchanged, {totals['changed']} changed, "
          f"{totals['added']} added, {totals['removed']} removed (moved pairs counted separately above)")

    if args.verified:
        bad = 0
        for v in load(args.verified):
            cur = new["districts"].get(str(v["district"]), {}).get(str(v["cut"]), {}).get(v["pid"])
            if cur is None or cur["bbls"] != sorted(v["bbls"]):
                bad += 1
                print(f"VERIFIED CLUSTER CHANGED: AD{v['district']} top {v['cut']}% {v['pid']} "
                      f"(checked {v.get('date')} by {v.get('reviewer')}): now "
                      f"{'absent' if cur is None else str(len(cur['bbls'])) + ' buildings'}")
        print(f"{bad} verified clusters need re-checking")
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
