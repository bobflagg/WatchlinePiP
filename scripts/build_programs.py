"""Build data/programs/program_flags.json: BBL -> program flags used by map.py's program test.

Inputs (data/programs/, plus artifacts/):
  omo_by_bbl.json, hwo_by_bbl.json   HPD Open Market Order (mdbu-nrqn, non-demolition) and Handyman Work Order
                                     (sbnd-xujn) charges aggregated by BBL: n, last (ERP emergency repair work).
  financed_by_bbl.json               HPD Affordable Housing Production by Building (hg8x-zxpr) by BBL.
  artifacts/Alternative-Enforcement-Program-Building-List.json   AEP list (address only; matched to PLUTO).
Flags: aep (on the AEP list), erp (an ERP work order created on/after --erp-since), fin (HPD-financed).
Run: uv run python scripts/build_programs.py [--erp-since 2024-12-09]
"""
import argparse, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
BORO = {"MN": "1", "BX": "2", "BK": "3", "QN": "4", "QNS": "4", "SI": "5"}


def load(name):
    return json.loads((ROOT / "data/programs" / name).read_text())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--erp-since", default="2024-12-09")
    args = ap.parse_args()
    import map as m
    m.load_env(None)
    import psycopg2
    conn = psycopg2.connect(next(os.environ[k] for k in ("JUSTFIX_DATABASE_URL", "POSTGRES_DSN", "DATABASE_URL") if os.environ.get(k)))
    cur = conn.cursor()

    flags = {}
    erp_n = 0
    for fn in ("omo_by_bbl.json", "hwo_by_bbl.json"):
        for r in load(fn):
            if r.get("last", "")[:10] >= args.erp_since:
                flags.setdefault(r["bbl"], {})["erp"] = max(flags.get(r["bbl"], {}).get("erp", ""), r["last"][:10])
    erp_n = sum("erp" in v for v in flags.values())
    for r in load("financed_by_bbl.json"):
        flags.setdefault(r["bbl"], {})["fin"] = r["last"][:10]

    aep = json.loads((ROOT / "artifacts/Alternative-Enforcement-Program-Building-List.json").read_text())
    miss = []
    for a in aep:
        addr = f"{a['phn']} {a['street_name']}".strip()
        cur.execute("select bbl from pluto_latest where borocode = %s and upper(address) = upper(%s)",
                    (BORO[a["borough"]], addr))
        rows = cur.fetchall()
        if not rows:
            miss.append(addr + " " + a["borough"])
        for (bbl,) in rows:
            flags.setdefault(bbl.strip(), {})["aep"] = 1
    out = ROOT / "data/programs/program_flags.json"
    out.write_text(json.dumps(flags, separators=(",", ":")))
    print(f"{len(flags)} BBLs; ERP since {args.erp_since}: {erp_n}; "
          f"financed: {sum('fin' in v for v in flags.values())}; "
          f"AEP matched {sum('aep' in v for v in flags.values())} of {len(aep)} (unmatched {len(miss)})")
    if miss:
        print("unmatched AEP sample:", miss[:10])


if __name__ == "__main__":
    main()
