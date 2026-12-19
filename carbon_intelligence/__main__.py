"""python -m carbon_intelligence ingest S01|S01R|S03|S04|POLICY FILE URL | brief [--private] | status | check"""
import argparse
import datetime as dt

import duckdb

from . import brief, store, updates


def main():
    ap = argparse.ArgumentParser(prog="carbon_intelligence")
    ap.add_argument("--db", default="data/carbon.duckdb")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("ingest")
    i.add_argument("source", choices=["S01", "S01R", "S03", "S04", "POLICY"])
    i.add_argument("file")
    i.add_argument("url")
    b = sub.add_parser("brief")
    b.add_argument("--out", default="output")
    b.add_argument("--private", action="store_true", help="add EU allowance data; for personal use only")
    sub.add_parser("status")
    sub.add_parser("check", help="see whether a source has something newer")
    a = ap.parse_args()
    try:
        con = store.connect(a.db)
    except duckdb.IOException as e:
        print(f"Cannot open {a.db}. If the Carbon Intelligence screens are open, close that window and try again.\n{e}")
        return 1
    if a.cmd == "ingest":
        result = store.ingest(con, a.source, a.file, a.url)
        print(result, a.file)
        if result == "rejected":
            print(con.execute("SELECT detail FROM runs ORDER BY started_at DESC LIMIT 1").fetchone()[0])
            return 1
    elif a.cmd == "brief":
        print(brief.write(con, a.out, dt.date.today(), a.private))
    elif a.cmd == "check":
        for s, result in updates.check(con).items():
            print(s, result)
    else:
        for s, days in (("S01", 100), ("S01R", 100), ("S03", 120), ("S04", 14)):
            print(s, store.health(con, s, days))
        for r in con.execute("SELECT source_id, outcome, count(*) FROM runs GROUP BY ALL ORDER BY ALL").fetchall():
            print(*r)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
