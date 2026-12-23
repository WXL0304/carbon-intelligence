"""DuckDB storage. Every row keeps the snapshot it came from; a repeat import adds nothing."""
import datetime as dt
import hashlib
from pathlib import Path

import duckdb
import pandas as pd

from . import berkeley, carb, eex, policy, registry

DEMO_DAY = dt.date(2030, 12, 20)
SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (snapshot_id TEXT PRIMARY KEY, source_id TEXT, file TEXT, version TEXT, data_through DATE, retrieved_at DATE, url TEXT);
CREATE TABLE IF NOT EXISTS runs (started_at TIMESTAMP, source_id TEXT, file TEXT, outcome TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS projects (project_id TEXT, name TEXT, registry TEXT, status TEXT, scope TEXT, type TEXT, reduction_removal TEXT, methodology TEXT, country TEXT, state TEXT, issued DOUBLE, retired_or_cancelled DOUBLE, remaining DOUBLE, topic TEXT, named_abandoned BOOLEAN, snapshot_id TEXT, PRIMARY KEY (project_id, snapshot_id));
CREATE TABLE IF NOT EXISTS credit_years (project_id TEXT, event TEXT, year INTEGER, quantity DOUBLE, snapshot_id TEXT, PRIMARY KEY (project_id, event, year, snapshot_id));
CREATE TABLE IF NOT EXISTS auctions (auction INTEGER, auction_date DATE, kind TEXT, instrument TEXT, price_type TEXT, settlement_usd DOUBLE, settlement_cad DOUBLE, reserve_usd DOUBLE, sold BIGINT, snapshot_id TEXT, PRIMARY KEY (auction, kind));
CREATE TABLE IF NOT EXISTS credit_events (project_id TEXT, registry TEXT, event TEXT, event_date DATE, reason TEXT, quantity DOUBLE, snapshot_id TEXT);
CREATE TABLE IF NOT EXISTS program_credits (project_id TEXT, registry_issued DOUBLE, program_issued DOUBLE, snapshot_id TEXT, PRIMARY KEY (project_id, snapshot_id));
CREATE TABLE IF NOT EXISTS policy_events (policy_id TEXT, jurisdiction TEXT, title TEXT, status TEXT, event_date DATE, observed_at DATE, summary TEXT, figures TEXT, source TEXT, source_type TEXT, url TEXT, reviewed BOOLEAN, snapshot_id TEXT, PRIMARY KEY (policy_id, snapshot_id));
CREATE TABLE IF NOT EXISTS eua_auctions (auction_date DATE, name TEXT, contract TEXT, status TEXT, zone TEXT, price_eur DOUBLE, volume DOUBLE, revenue_eur DOUBLE, snapshot_id TEXT, PRIMARY KEY (auction_date, name, contract, snapshot_id));
"""


def connect(path=":memory:"):
    con = duckdb.connect(str(path))
    con.execute(SCHEMA)
    return con


def _insert(con, table, df):
    cols = ", ".join(df.columns)
    con.register("incoming", df)
    con.execute(f"INSERT INTO {table} ({cols}) SELECT {cols} FROM incoming")
    con.unregister("incoming")


def save(con, snapshot, tables):
    """Store one snapshot and its rows, or nothing at all."""
    con.execute("BEGIN")
    try:
        con.execute("INSERT INTO snapshots VALUES (?,?,?,?,?,?,?)", snapshot)
        for table, df in tables:
            _insert(con, table, df.assign(snapshot_id=snapshot[0]))
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise


def is_demo(con):
    """True when the database holds the invented sample."""
    return bool(con.execute("SELECT 1 FROM snapshots WHERE starts_with(snapshot_id, 'demo-') LIMIT 1").fetchone())


def today(con):
    """Today, or the fixed day of the invented sample, so that it never looks out of date."""
    return DEMO_DAY if is_demo(con) else dt.date.today()


def ingest(con, source, path, url, retrieved_at=None):
    """Import one file. Returns 'imported', 'unchanged' or 'rejected'; a rejected file changes no data."""
    path = Path(path)
    started = dt.datetime.now()
    outcome, detail = "imported", ""
    try:
        if is_demo(con):
            raise ValueError("this database holds the invented sample; import real files into another one")
        sid = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
        if con.execute("SELECT 1 FROM snapshots WHERE snapshot_id = ?", [sid]).fetchone():
            outcome = "unchanged"
        else:
            if source == "S01":
                version, through = berkeley.meta(path)
                projects, years = berkeley.read(path)
                tables = [("projects", projects), ("credit_years", years)]
            elif source == "S03":
                rows = pd.DataFrame(carb.read(path))
                version, through = f"auction {rows.auction[0]}", rows.auction_date[0]
                tables = [("auctions", rows)]
            elif source == "S01R":
                version, through = registry.meta(path)
                tables = [("credit_events", registry.read(path)), ("program_credits", registry.read_programs(path))]
            elif source == "POLICY":
                rows = policy.read(path)
                version, through = "policy events", rows.observed_at.max()
                tables = [("policy_events", rows)]
            elif source == "S04":
                rows = eex.read(path)
                version, through = "EUA primary auctions", rows.auction_date.max()
                tables = [("eua_auctions", rows)]
            else:
                raise ValueError(f"no importer for {source}")
            save(con, [sid, source, path.name, version, through, retrieved_at or dt.date.today(), url], tables)
    except Exception as e:  # keep the last good data, record why
        outcome, detail = "rejected", f"{type(e).__name__}: {e}"[:300]
    con.execute("INSERT INTO runs VALUES (?,?,?,?,?)", [started, source, path.name, outcome, detail])
    return outcome


def latest(con, source):
    row = con.execute("SELECT snapshot_id, version, data_through, retrieved_at, url FROM snapshots WHERE source_id = ? ORDER BY data_through DESC, retrieved_at DESC, rowid DESC LIMIT 1", [source]).fetchone()
    if not row:
        raise LookupError(f"no data for {source}")
    return dict(zip(("snapshot_id", "version", "data_through", "retrieved_at", "url"), row))


def health(con, source, max_age_days, today=None):
    """'ok', 'stale' or 'missing', judged by the data-through date rather than the last run."""
    try:
        s = latest(con, source)
    except LookupError:
        return "missing"
    return "stale" if ((today or dt.date.today()) - s["data_through"]).days > max_age_days else "ok"
