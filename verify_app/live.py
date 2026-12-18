"""Read-only live lookups: Postgres (PLUTO, HPD tables) and Neo4j (portfolio, Landlord links).

Every lookup returns {"ok": True, "data": ...} or {"ok": False, "reason": "..."}; nothing raises into the
caller, and a reason names the failure class only, never connection strings, hosts or driver messages.
Credentials come from .env at runtime (JUSTFIX_DATABASE_URL, then POSTGRES_DSN, then DATABASE_URL;
NEO4J_URI/USER/PASSWORD[/DATABASE]) and are never printed, logged or sent to the browser."""
import os
import threading
from pathlib import Path

from . import data

PG_ENV = ("JUSTFIX_DATABASE_URL", "POSTGRES_DSN", "DATABASE_URL")
NEO_ENV = ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD")
OLD_BEFORE = "2022-01-01"          # VERIFICATION.md: "inspected before 2022"
CONNECT_TIMEOUT = 6
STATEMENT_TIMEOUT_MS = 20000

SQL_PLUTO = """
select trim(bbl) as bbl, address, unitsres as units, nullif(yearbuilt, 0) as year, ownername
from pluto_latest where trim(bbl) = any(%(bbls)s)"""

SQL_VIOLATIONS = """
select trim(bbl) as bbl, count(*) as open_c,
       count(*) filter (where inspectiondate < %(cut)s::date) as before_cut,
       max(inspectiondate)::text as latest
from hpd_violations
where class = 'C' and violationstatus = 'Open' and trim(bbl) = any(%(bbls)s)
group by trim(bbl)"""

SQL_DATA_THROUGH = "select max(inspectiondate)::text as data_through from hpd_violations where inspectiondate <= current_date"

# Same selection rule as map.py's SQL_HPD (latest registration per BBL and contact type), plus business address.
SQL_REGISTRATION = """
select distinct on (trim(r.bbl), c.type) trim(r.bbl) as bbl, c.type, r.registrationid, r.buildingid,
       r.lastregistrationdate::text as registered, r.registrationenddate::text as expires,
       case when c.type = 'CorporateOwner' then c.corporationname
            else trim(concat_ws(' ', c.firstname, c.lastname)) end as name,
       nullif(trim(concat_ws(' ', c.businesshousenumber, c.businessstreetname, c.businessapartment, c.businesscity,
                             c.businessstate, c.businesszip)), '') as business_address
from hpd_registrations r
join hpd_contacts c on c.registrationid = r.registrationid
where trim(r.bbl) = any(%(bbls)s) and c.type in ('HeadOfficer', 'CorporateOwner')
order by trim(r.bbl), c.type, r.lastregistrationdate desc nulls last, r.registrationid desc"""

SQL_LITIGATION = """
select trim(bbl) as bbl, casetype, casestatus, caseopendate::text as opened, findingofharassment
from hpd_litigations where trim(bbl) = any(%(bbls)s)
order by trim(bbl), caseopendate desc nulls last"""


def ok(data_):
    return {"ok": True, "data": data_}


def unavailable(reason):
    return {"ok": False, "reason": reason}


def load_env(env_file=None):
    """Load .env into the process environment (shell variables win). Prints nothing."""
    try:
        from dotenv import find_dotenv, load_dotenv
    except ImportError:
        return False
    path = env_file or find_dotenv(usecwd=True) or str(data.ROOT / ".env")
    if not os.path.isfile(path):
        return False
    load_dotenv(path, override=False)
    return True


def pg_dsn(environ=None):
    env = os.environ if environ is None else environ
    return next((env[k] for k in PG_ENV if env.get(k)), None)


def drift(ours, live, ours_through=None, live_through=None):
    """Compare our snapshot count with a live one. Small differences are expected, so label them, don't flag them."""
    if ours is None or live is None:
        return {"kind": "unknown", "text": "not compared"}
    diff = live - ours
    if diff == 0:
        return {"kind": "same", "text": "same as ours", "diff": 0}
    tol = max(3, round(0.05 * ours))
    when = (f" (ours is a snapshot through {ours_through}" + (f"; live through {live_through}" if live_through else "") + ")") if ours_through else ""
    if abs(diff) <= tol:
        return {"kind": "small", "diff": diff, "text": f"{diff:+d} vs ours: small difference, expected{when}"}
    return {"kind": "large", "diff": diff, "text": f"{diff:+d} vs ours: large difference, needs an explanation{when}"}


class _EvidenceDB:
    """What map.evidence() needs: cypher('path', a=, b=) against the same read-only Neo4j session."""

    def __init__(self, run):
        self.run = run

    def cypher(self, name, /, **params):
        return self.run(name, params)


class Live:
    def __init__(self, env_file=None, pg_connect=None, neo_driver=None, environ=None):
        self.env_file = env_file
        self._pg_connect, self._neo_factory, self._environ = pg_connect, neo_driver, environ
        self._driver, self._lock = None, threading.Lock()
        self.loaded = load_env(env_file) if environ is None else True

    # ------------------------------------------------------------------ connections
    def _env(self, key):
        return (os.environ if self._environ is None else self._environ).get(key)

    def _pg(self):
        dsn = pg_dsn(self._environ)
        if not dsn:
            raise _Missing("Postgres credentials not set (JUSTFIX_DATABASE_URL, POSTGRES_DSN or DATABASE_URL in .env)")
        if self._pg_connect:
            return self._pg_connect(dsn)
        import psycopg2
        import psycopg2.extras
        conn = psycopg2.connect(dsn, cursor_factory=psycopg2.extras.RealDictCursor, connect_timeout=CONNECT_TIMEOUT,
                                options=f"-c statement_timeout={STATEMENT_TIMEOUT_MS}")
        conn.set_session(readonly=True, autocommit=True)
        return conn

    def _neo(self):
        if self._driver is None:
            if not all(self._env(k) for k in NEO_ENV):
                raise _Missing("Neo4j credentials not set (NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD in .env)")
            if self._neo_factory:
                self._driver = self._neo_factory(self._env("NEO4J_URI"), (self._env("NEO4J_USER"), self._env("NEO4J_PASSWORD")))
            else:
                from neo4j import GraphDatabase
                self._driver = GraphDatabase.driver(self._env("NEO4J_URI"), auth=(self._env("NEO4J_USER"), self._env("NEO4J_PASSWORD")),
                                                    connection_timeout=CONNECT_TIMEOUT, connection_acquisition_timeout=CONNECT_TIMEOUT + 4,
                                                    max_transaction_retry_time=2)
        return self._driver

    def _cypher(self, name, params):
        db = self._env("NEO4J_DATABASE")
        kw = {"default_access_mode": "READ"}
        if db:
            kw["database"] = db
        with self._neo().session(**kw) as s:
            return [r.data() for r in s.run(data.wl_map().Q[name], params)]

    def close(self):
        if self._driver is not None:
            try:
                self._driver.close()
            finally:
                self._driver = None

    # ------------------------------------------------------------------ Postgres
    def postgres(self, bbls):
        """{'pluto','violations','registration','litigation','data_through'} keyed by BBL, or unavailable."""
        bbls = list(bbls)
        try:
            conn = self._pg()
        except _Missing as e:
            return unavailable(str(e))
        except Exception as e:
            return unavailable(f"Postgres unreachable ({type(e).__name__})")
        try:
            def q(sql, **p):
                with conn.cursor() as cur:
                    cur.execute(sql, p)
                    return [dict(r) for r in cur.fetchall()]
            out = {"pluto": {r["bbl"]: r for r in q(SQL_PLUTO, bbls=bbls)},
                   "violations": {r["bbl"]: r for r in q(SQL_VIOLATIONS, bbls=bbls, cut=OLD_BEFORE)},
                   "registration": {}, "litigation": {}}
            for r in q(SQL_REGISTRATION, bbls=bbls):
                out["registration"].setdefault(r["bbl"], {})[r["type"]] = r
            for r in q(SQL_LITIGATION, bbls=bbls):
                out["litigation"].setdefault(r["bbl"], []).append(r)
            out["data_through"] = (q(SQL_DATA_THROUGH) or [{}])[0].get("data_through")
            return ok(out)
        except Exception as e:
            return unavailable(f"Postgres query failed ({type(e).__name__})")
        finally:
            try:
                conn.close()
            except Exception:
                pass

    # ------------------------------------------------------------------ Neo4j
    def neo4j(self, bbls):
        """{'lots': {bbl: {pid, landlords}}, 'edges': [...], 'evidence': {...}} or unavailable."""
        bbls = list(bbls)
        try:
            with self._lock:
                rows = self._cypher("lot_graph", {"bbls": bbls})
                lots = {r["bbl"]: {"pid": r.get("pid"), "landlords": r.get("landlords") or []} for r in rows}
                ids = sorted({x["nodeId"] for v in lots.values() for x in v["landlords"]})
                edges = self._cypher("edges", {"ids": ids}) if ids else []
                members = [{"landlords": lots.get(b, {}).get("landlords", [])} for b in bbls]
                try:
                    evidence = data.wl_map().evidence(members, edges, _EvidenceDB(self._cypher))
                except Exception as e:
                    evidence = {"strength": "unknown", "label": f"link evidence not available ({type(e).__name__})", "details": []}
            return ok({"lots": lots, "edges": edges, "evidence": evidence})
        except _Missing as e:
            return unavailable(str(e))
        except Exception as e:
            return unavailable(f"Neo4j unavailable ({type(e).__name__})")


class _Missing(Exception):
    pass


def cluster_live(live, cluster, ours, ours_through=None):
    """Live view of one cluster: per-building values beside ours, plus the cluster's graph evidence.

    `cluster` is the snapshot entry (pid, bbls); `ours` maps bbl -> {units, open_c} from our saved data."""
    bbls = cluster["bbls"]
    pg, neo = live.postgres(bbls), live.neo4j(bbls)
    out = {"postgres": {k: v for k, v in pg.items() if k != "data"}, "neo4j": {k: v for k, v in neo.items() if k != "data"},
           "buildings": {}, "evidence": None, "portfolio_note": None, "data_through": None}
    if pg["ok"]:
        d = pg["data"]
        out["data_through"] = d["data_through"]
        for b in bbls:
            p, v = d["pluto"].get(b), d["violations"].get(b)
            reg = d["registration"].get(b, {})
            lit = d["litigation"].get(b, [])
            o = ours.get(b, {})
            open_c = v["open_c"] if v else 0
            out["buildings"][b] = {
                "pluto": p, "open_c": open_c, "before_2022": v["before_cut"] if v else 0, "latest_violation": v["latest"] if v else None,
                "open_c_drift": drift(o.get("open_c"), open_c, ours_through, d["data_through"]),
                "units_drift": drift(o.get("units"), p["units"] if p else None),
                "officer": reg.get("HeadOfficer"), "corporate_owner": reg.get("CorporateOwner"),
                "building_id": next((r["buildingid"] for r in reg.values() if r.get("buildingid")), None),
                "litigation": lit, "open_7a": any(l["casetype"] == "7A" and l["casestatus"] == "PENDING" for l in lit),
            }
    if neo["ok"]:
        n = neo["data"]
        out["evidence"] = n["evidence"]
        pids = {v["pid"] for v in n["lots"].values() if v["pid"]}
        out["portfolio_note"] = (f"Live portfolio: {', '.join(sorted(pids)) or 'none'}. Ids are reassigned when the graph is rebuilt; "
                                 "the cluster is matched by its buildings, not its id.")
        for b in bbls:
            out["buildings"].setdefault(b, {})["landlords"] = n["lots"].get(b, {}).get("landlords", [])
    return out
