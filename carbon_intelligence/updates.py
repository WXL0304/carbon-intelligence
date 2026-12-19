"""See whether a source has something newer. Reads two public pages; downloads no data files."""
import re
import urllib.request

PAGES = {"S01": "https://gspp.berkeley.edu/berkeley-carbon-trading-project/offsets-database",
         "S03": "https://ww2.arb.ca.gov/our-work/programs/cap-and-trade-program/auction-information/auction-notices-and-reports"}


def newest(source, html):
    pattern = r"Offsets-Database--v(\d{4}-\d{2})" if source == "S01" else r"Joint Auction #(\d+)"
    found = re.findall(pattern, html)
    if not found:
        raise ValueError("nothing recognisable on the page")
    return max(found) if source == "S01" else max(map(int, found))


def check(con):
    out = {}
    for s, url in PAGES.items():
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "carbon-intelligence (personal research)"}), timeout=30) as r:
                there = newest(s, r.read().decode("utf-8", "replace"))
        except Exception as e:
            out[s] = f"could not check: {type(e).__name__}: {e}"
            continue
        row = con.execute("SELECT version FROM snapshots WHERE source_id = 'S01' ORDER BY data_through DESC, retrieved_at DESC, rowid DESC LIMIT 1" if s == "S01"
                          else "SELECT max(auction) FROM auctions").fetchone()
        here = row[0].lstrip("v") if s == "S01" and row else (row[0] if row else None)
        out[s] = "up to date" if here == there else f"newer item listed: {there} (have {here})"
    return out
