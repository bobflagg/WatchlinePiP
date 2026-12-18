"""Save and remove verified-cluster records. Writes go through scripts/verify_cluster.py (record()), so
entries in data/verified_clusters.json have exactly the shape the CLI writes. No second store."""
import importlib.util
import json
import threading
from pathlib import Path

from . import data

VERIFIED = data.ROOT / "data" / "verified_clusters.json"
SECTIONS = ["building", "violations", "program", "ownership", "spatial"]
RESULTS = ("ok", "differs", "not checked")
OWNERSHIP = ("confirmed", "could not confirm")
_lock = threading.Lock()
_vc = None


class SaveError(ValueError):
    """The request is not acceptable; the message is shown to the reviewer."""


def verify_cluster():
    global _vc
    if _vc is None:
        spec = importlib.util.spec_from_file_location("watchline_verify_cluster", data.ROOT / "scripts" / "verify_cluster.py")
        _vc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_vc)
    return _vc


def read_entries(path=VERIFIED):
    p = Path(path)
    return json.loads(p.read_text()) if p.is_file() else []


def find_entry(entries, district, bbls):
    """The entry for this cluster: same district and a shared building (ids are reassigned; BBLs are not)."""
    b = set(bbls)
    return next((e for e in entries if e["district"] == int(district) and b & set(e["bbls"])), None)


def _clean(s):
    return " ".join(str(s or "").split())


def compose_notes(cluster, payload, labels, snapshot_name):
    """The note text stored with the entry. Says what was not checked, and what each item came to."""
    reviewer = _clean(payload.get("reviewer"))
    not_checked = _clean(payload.get("not_checked"))
    if not reviewer:
        raise SaveError("Enter your name as reviewer.")
    if not not_checked:
        raise SaveError("Say what you did not check (write 'nothing' only if every item was checked).")
    results = payload.get("results") or {}
    bbls = set(cluster["bbls"])
    counts = {s: {r: 0 for r in RESULTS} for s in SECTIONS}
    differs, unchecked = [], []
    for s in SECTIONS:
        for b in cluster["bbls"]:
            r = results.get(f"{s}|{b}", "not checked")
            if r not in RESULTS:
                raise SaveError(f"Unknown result {r!r} for {s}.")
            counts[s][r] += 1
            if r == "differs":
                differs.append(f"{s} {labels.get(b, b)}")
            elif r == "not checked":
                unchecked.append(f"{s} {labels.get(b, b)}")
    for k in results:
        sec, _, b = k.partition("|")
        if sec not in SECTIONS + ["own-overall"] or (sec != "own-overall" and b not in bbls):
            raise SaveError(f"Unknown item {k!r}.")
    own = results.get("own-overall")
    if own is not None and own not in OWNERSHIP:
        raise SaveError("Unknown ownership answer.")
    lines = []
    if _clean(payload.get("notes")):
        lines.append(_clean(payload["notes"]))
    lines.append(f"NOT CHECKED: {not_checked}")
    lines.append(f"Ownership call: {own or 'not answered'}.")
    lines.append("Items ok/differs/not checked: " + "; ".join(
        f"{s} {c['ok']}/{c['differs']}/{c['not checked']}" for s, c in counts.items()) + ".")
    if differs:
        lines.append("Differs: " + "; ".join(differs) + ".")
    if unchecked:
        lines.append(f"Items left not checked: {len(unchecked)} of {len(SECTIONS) * len(cluster['bbls'])}.")
    if _clean(payload.get("other")):
        lines.append(f"Other flags: {_clean(payload['other'])}")
    lines.append(f"Recorded in verify_app against snapshot {snapshot_name}.")
    return reviewer, "\n".join(lines)


def save(path, snapshot_path, snap, district, pid, payload, labels):
    cluster = next((c for c in data.district_clusters(snap, district) if c["pid"] == pid), None)
    if cluster is None:
        raise SaveError("No such cluster.")
    reviewer, notes = compose_notes(cluster, payload, labels, Path(snapshot_path).name)
    with _lock:
        verify_cluster().record(path, snapshot_path, int(district), pid, reviewer, notes)
        return find_entry(read_entries(path), district, cluster["bbls"])


def remove(path, snapshot_path, snap, district, pid):
    cluster = next((c for c in data.district_clusters(snap, district) if c["pid"] == pid), None)
    if cluster is None:
        raise SaveError("No such cluster.")
    with _lock:
        if find_entry(read_entries(path), district, cluster["bbls"]) is None:
            raise SaveError("There is no saved entry for this cluster.")
        verify_cluster().record(path, snapshot_path, int(district), pid, remove=True)
