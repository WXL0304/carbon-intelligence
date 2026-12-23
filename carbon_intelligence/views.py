"""Read-only queries behind the screens. Each one uses only the newest snapshot of its source."""
import duckdb

from . import store

SOURCES = {"S01": ("UC Berkeley offsets database", 100), "S01R": ("UC Berkeley registry files", 100), "S03": ("CARB auction reports", 120),
           "S04": ("EEX EUA auctions (private)", 14), "POLICY": ("Policy events", 30)}
CITE = {"S01": "Berkeley Carbon Trading Project, Voluntary Registry Offsets Database {version}, CC BY 4.0",
        "S01R": "Berkeley Carbon Trading Project, VROD registry files {version}, CC BY 4.0",
        "S03": "CARB and MELCCFP, joint auction summary results reports", "S04": "EEX, EUA primary auction report. Personal, non-commercial use only"}


def cite(con, source, snap):
    """The source of a snapshot in words. The invented sample must never name a real publisher."""
    return "Invented sample data, not market data" if store.is_demo(con) else CITE[source].format(**snap)


def connect(path):
    return duckdb.connect(str(path), read_only=True)


def where(f):
    """SQL filter for projects p. f may hold registry, type, country and state lists, topic, abandoned and text."""
    parts, args = ["p.snapshot_id = (SELECT snapshot_id FROM snapshots WHERE source_id = 'S01' ORDER BY data_through DESC, retrieved_at DESC, rowid DESC LIMIT 1)"], []
    for k in ("registry", "type", "country", "state"):
        if f.get(k):
            parts.append(f"p.{k} IN ({', '.join('?' * len(f[k]))})")
            args += f[k]
    if f.get("topic"):
        parts.append("p.topic = ?")
        args.append(f["topic"])
    if f.get("abandoned"):
        parts.append("p.named_abandoned")
    if f.get("text"):
        parts.append("(contains(lower(p.name), lower(?)) OR lower(p.project_id) = lower(?))")
        args += [f["text"], f["text"]]
    return " AND ".join(parts), args


def choices(con, column):
    if column not in ("registry", "type", "country", "state"):
        raise ValueError(column)
    extra = " AND country = 'United States'" if column == "state" else ""
    return [r[0] for r in con.execute(f"SELECT DISTINCT {column} FROM projects WHERE {column} IS NOT NULL{extra} ORDER BY 1").fetchall()]


def totals(con, f):
    w, a = where(f)
    return dict(zip(("projects", "issued", "retired_or_cancelled", "us_projects"), con.execute(
        f"SELECT count(*), coalesce(sum(issued), 0), coalesce(sum(retired_or_cancelled), 0), count(*) FILTER (country = 'United States') FROM projects p WHERE {w}", a).fetchone()))


# Credits moving to California are cancelled at the registry some time after California issues its own.
# Until then the source adds both. The overlap is what it shows above the larger of the two sides.
OVERLAP = "CASE WHEN c.project_id IS NULL THEN 0 ELSE greatest(0, p.issued - greatest(c.registry_issued, c.program_issued)) END"
JOIN = """LEFT JOIN program_credits c ON c.project_id = p.project_id AND c.snapshot_id =
    (SELECT snapshot_id FROM snapshots WHERE source_id = 'S01R' ORDER BY data_through DESC, retrieved_at DESC, rowid DESC LIMIT 1)"""


def overlap(con, f):
    """(projects, credits) that the source may count twice."""
    w, a = where(f)
    return con.execute(f"SELECT count(*) FILTER (o > 1), coalesce(sum(o), 0) FROM (SELECT {OVERLAP} AS o FROM projects p {JOIN} WHERE {w})", a).fetchone()


def by_year(con, f):
    w, a = where(f)
    return con.execute(f"""SELECT y.year, y.event, sum(y.quantity) AS quantity FROM credit_years y
        JOIN projects p ON p.project_id = y.project_id AND p.snapshot_id = y.snapshot_id WHERE {w} GROUP BY ALL ORDER BY 1, 2""", a).df()


def projects(con, f):
    w, a = where(f)
    return con.execute(f"""SELECT p.project_id, name, registry, status, type, reduction_removal, methodology, country, state, named_abandoned,
        issued, {OVERLAP} AS maybe_counted_twice, retired_or_cancelled, remaining FROM projects p {JOIN} WHERE {w} ORDER BY issued DESC, p.project_id""", a).df()


def retired_by_month(con, f, months=24):
    w, a = where(f)
    return con.execute(f"""WITH s AS (SELECT snapshot_id, data_through FROM snapshots WHERE source_id = 'S01R' ORDER BY data_through DESC, retrieved_at DESC, rowid DESC LIMIT 1)
        SELECT date_trunc('month', e.event_date)::DATE AS month, sum(e.quantity) AS quantity FROM credit_events e JOIN s USING (snapshot_id)
        JOIN projects p ON p.project_id = e.project_id
        WHERE {w} AND e.event = 'retired' AND e.event_date <= s.data_through
        AND e.event_date >= date_trunc('month', s.data_through) - to_months({int(months) - 1}) GROUP BY 1 ORDER BY 1""", a).df()


def auctions(con, kind="current"):
    return con.execute("SELECT a.*, s.url FROM auctions a JOIN snapshots s USING (snapshot_id) WHERE kind = ? ORDER BY auction_date", [kind]).df()


def eua(con):
    return con.execute("""SELECT auction_date, name, zone, contract, status, price_eur, volume FROM eua_auctions
        WHERE snapshot_id = (SELECT snapshot_id FROM snapshots WHERE source_id = 'S04' ORDER BY data_through DESC, retrieved_at DESC, rowid DESC LIMIT 1) ORDER BY auction_date""").df()


def policies(con):
    return con.execute("""SELECT * EXCLUDE (snapshot_id) FROM policy_events WHERE snapshot_id =
        (SELECT snapshot_id FROM snapshots WHERE source_id = 'POLICY' ORDER BY data_through DESC, retrieved_at DESC, rowid DESC LIMIT 1)
        ORDER BY event_date DESC NULLS LAST, policy_id""").df()


def snapshots(con):
    return con.execute("SELECT source_id, version, data_through, retrieved_at, file, url, snapshot_id FROM snapshots ORDER BY source_id, data_through DESC").df()


def failures(con):
    """Files whose newest import attempt failed."""
    return con.execute("""SELECT source_id, file, detail, started_at FROM runs
        QUALIFY row_number() OVER (PARTITION BY source_id, file ORDER BY started_at DESC) = 1 AND outcome = 'rejected'""").df()


def csv(df, cited, snap):
    """CSV with the source on every row. Text that a spreadsheet would run as a formula is made plain."""
    out = df.copy()
    for c in out.select_dtypes(include=["object", "string"]):
        out[c] = out[c].map(lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@\t" and v[:1] else v)
    out["source"] = cited
    out["source_url"] = snap["url"]
    out["data_through"] = snap["data_through"]
    return out.to_csv(index=False).encode("utf-8-sig")
