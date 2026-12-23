"""A small invented database for trying the tool without any download. Nothing in it is market data.

The invented figures go through the same checks as real files. They live in their own database, the
dates are in 2030, and the screens, the brief and the CSV files say that the data is invented.
"""
import datetime as dt
import io
import os
from pathlib import Path

import pandas as pd

from . import berkeley, carb, policy, registry, store

URL = "https://example.org/invented-sample"
THROUGH = dt.date(2030, 10, 31)
# name, registry, type, reduction or removal, country, state, credits issued each year from 2026 to 2030, share retired
PROJECTS = [
    ("Sample basalt on farmland", "Sample Registry A", "Enhanced Rock Weathering", "Removal", "United States", "US-IA", (0, 400, 900, 1500, 2100), 0.30),
    ("Sample olivine on pasture", "Sample Registry A", "Enhanced Rock Weathering", "Removal", "Brazil", None, (0, 0, 300, 800, 1200), 0.20),
    ("Sample abandoned mine 1", "Sample Registry B", "Mine Methane Capture", "Reduction", "United States", "US-KY", (22000, 24000, 21000, 19000, 15000), 0.70),
    ("Sample abandoned mine 2", "Sample Registry B", "Mine Methane Capture", "Reduction", "United States", "US-PA", (8000, 9500, 9000, 7000, 6000), 0.55),
    ("Sample working mine", "Sample Registry C", "Mine Methane Capture", "Reduction", "Australia", None, (31000, 28000, 30000, 26000, 20000), 0.60),
    ("Sample forest", "Sample Registry C", "Improved Forest Management", "Mixed", "United States", "US-OR", (50000, 52000, 47000, 45000, 30000), 0.45),
    ("Sample cookstoves", "Sample Registry D", "Cookstoves", "Reduction", "Kenya", None, (64000, 70000, 72000, 61000, 40000), 0.80),
    ("Sample landfill gas", "Sample Registry B", "Landfill Methane", "Reduction", "Mexico", None, (12000, 12000, 11000, 11000, 9000), 0.65),
]
# number, date, settlement, reserve (USD), allowances sold; then the same for the advance auction
AUCTIONS = [
    (91, "November 15, 2028", 24.10, 21.00, 5200000, 23.60, 610000), (92, "February 14, 2029", 25.35, 22.10, 5150000, 24.80, 600000),
    (93, "May 16, 2029", 27.90, 22.10, 5100000, 27.05, 600000), (94, "August 15, 2029", 26.45, 22.10, 5080000, 26.00, 590000),
    (95, "November 14, 2029", 28.20, 22.10, 5050000, 27.75, 590000), (96, "February 20, 2030", 30.05, 23.20, 4990000, 29.40, 580000),
    (97, "May 15, 2030", 29.15, 23.20, 4950000, 28.80, 575000), (98, "August 21, 2030", 31.60, 23.20, 4900000, 30.95, 570000),
    (99, "November 20, 2030", 32.40, 23.20, 4880000, 31.85, 565000),
]
POLICIES = [
    ("D1", "Sampleland", "Invented carbon market law", "effective", "2030-07-01", "It starts a carbon market for power plants."),
    ("D2", "Sampleland", "Invented rule for soil projects", "proposed", "2030-11-01", "It would accept rock weathering credits."),
    ("D3", "Exampleland", "Invented register of credits", "interim", "", "A temporary register is in use."),
    ("D4", "Exampleland", "Invented methane rule", "adopted", "2030-09-15", "Closed mines must measure methane."),
]


def projects():
    rows = []
    for i, (name, reg, kind, sort, country, state, issued, share) in enumerate(PROJECTS, 1):
        retired = [0] + [round(q * share / 10) * 10 for q in issued[:-1]]        # used in the year after issue
        row = {"Project ID": f"DEMO{i}", "Project Name": name, "Voluntary Registry": reg, "Voluntary Status": "Registered", "Scope": "Invented",
               "Type": kind, "Reduction / Removal": sort, "Methodology / Protocol": "Invented method", "Country": country, "State": state,
               "Total Credits Issued": sum(issued), "Total Credits Retired": sum(retired), "Total Credits Remaining": sum(issued) - sum(retired)}
        for year, q, r in zip(range(2026, 2031), issued, retired):
            row[f"{year}.1"], row[f"{year}.3"] = r, q
        rows.append(row)
    return berkeley.normalise(pd.DataFrame(rows))


def retirements(years):
    """Spread each project's retired credits over the months of the year."""
    rows = []
    for r in years[years.event == "retired_or_cancelled"].itertuples():
        months = 10 if r.year == THROUGH.year else 12
        part = r.quantity // months
        for m in range(1, months + 1):
            rows.append((r.project_id, "Sample", "retired", dt.date(r.year, m, 15), "Invented", part if m < months else r.quantity - part * (months - 1)))
    return pd.DataFrame(rows, columns=["project_id", "registry", "event", "event_date", "reason", "quantity"])


def auction(number, date, price, floor, sold, later, later_sold):
    """Written in the layout of an auction report and read by the same code. CAD is USD times 1.4."""
    cad = 1.4
    return pd.DataFrame(carb.parse(f"""Joint Auction #{number}
held a joint auction on {date}. The auction included
Total Allowances {sold:,} {later_sold:,}
Sold at Auction
Auction Reserve Price ${floor:.2f} ${floor * cad:.2f} ${floor:.2f} ${floor * cad:.2f}
Settlement Price ${price:.2f} ${price * cad:.2f} ${later:.2f} ${later * cad:.2f}
"""))


def policies():
    rows = [dict(zip(policy.FIELDS, (i, where, title, status, day, "2030-12-18", text, "", "Invented sample data, not a real policy", "primary", URL, "no")))
            for i, where, title, status, day, text in POLICIES]
    return policy.read(io.StringIO(pd.DataFrame(rows, columns=policy.FIELDS).to_csv(index=False)))


def build(path):
    """Write the sample database. An earlier sample is replaced; a database with real data is refused."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        old = store.connect(path)
        mine = store.is_demo(old)
        old.close()
        if not mine:
            raise ValueError(f"{path} holds other data and was not changed")
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)
    con = store.connect(new)
    seen = store.DEMO_DAY

    def save(source, name, version, through, tables):
        store.save(con, [f"demo-{name}", source, f"invented {name}", version, through, seen, URL], tables)

    p, years = projects()
    save("S01", "projects", "invented sample", THROUGH, [("projects", p), ("credit_years", years)])
    both = registry.programs(pd.Series({"DEMO3": 90000.0}), pd.Series({"DEMO3": 95000.0}))
    save("S01R", "retirements", "invented sample", THROUGH, [("credit_events", retirements(years)), ("program_credits", both)])
    for a in AUCTIONS:
        rows = auction(*a)
        save("S03", f"auction-{a[0]}", f"auction {a[0]}", rows.auction_date[0], [("auctions", rows)])
    rows = policies()
    save("POLICY", "policies", "policy events", rows.observed_at.max(), [("policy_events", rows)])
    con.close()
    os.replace(new, path)
    return path
