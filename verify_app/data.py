"""Snapshot loading and district rate. Works offline: no credentials, no network."""
import json
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SNAPSHOT = ROOT / "data" / "snapshots" / "2026-12-10-ranked.json"
# Saved query results holding every 6+ unit building in AD86 (written by map.py --dump-fixture).
DEFAULT_FIXTURE = ROOT / "data" / "fixtures" / "ad86_clusters.json"
MIN_UNITS = 6


def load_snapshot(path=DEFAULT_SNAPSHOT):
    with open(path) as f:
        snap = json.load(f)
    if snap.get("format", 1) < 2:
        raise ValueError(f"{path}: format-1 snapshots are not supported (need format 2, a ranked snapshot)")
    return snap


def district_clusters(snap, district):
    """Clusters of one district, best rank first. Each is the snapshot entry plus its `pid`."""
    d = snap["districts"].get(str(district), {})
    out = [{"pid": pid, **c} for pid, c in d.items()]
    out.sort(key=lambda c: c["rank"])
    return out


def district_rate(lots):
    """Total open Class C / total units over all 6+ unit buildings, as an exact Fraction (or None)."""
    lots = [l for l in lots if (l.get("units") or 0) >= MIN_UNITS]
    units = sum(l["units"] for l in lots)
    return Fraction(sum(l["openc"] for l in lots), units) if units else None


def load_district_rate(path=DEFAULT_FIXTURE):
    """(rate, note). The rate comes from the saved AD86 fixture; returns (None, reason) if unavailable."""
    try:
        with open(path) as f:
            lots = json.load(f)["lots"]
    except (OSError, ValueError, KeyError) as e:
        return None, f"district rate not available: {type(e).__name__} reading {Path(path).name}"
    return district_rate(lots), f"from {Path(path).name} ({len(lots)} buildings)"


def cluster_row(c):
    """List-row view of a cluster. Rates stay exact in `score_frac`; `score` is rounded for display."""
    return {"pid": c["pid"], "rank": c["rank"], "score": round(c["score"], 2),
            "buildings": len(c["bbls"]), "units": c["units"], "open_c": c["open_c"]}


def list_payload(snap, district, rate, rate_note):
    return {
        "district": int(district),
        "snapshot": {"generated": snap.get("generated"), "data_through": snap.get("data_through"),
                     "label": snap.get("label")},
        "rate": None if rate is None else {"num": rate.numerator, "den": rate.denominator,
                                           "display": round(float(rate), 2)},
        "rate_note": rate_note,
        "clusters": [cluster_row(c) for c in district_clusters(snap, district)],
    }
