"""Read the UC Berkeley Voluntary Registry Offsets Database (CC BY 4.0)."""
import re

import pandas as pd

YEARS = [str(y) for y in range(1996, 2100)]
KEEP = {
    "Project ID": "project_id", "Project Name": "name", "Voluntary Registry": "registry",
    "Voluntary Status": "status", "Scope": "scope", "Type": "type",
    "Reduction / Removal": "reduction_removal", "Methodology / Protocol": "methodology",
    "Country": "country", "State": "state", "Total Credits Issued": "issued",
    "Total Credits Retired": "retired_or_cancelled", "Total Credits Remaining": "remaining",
}


STATES = dict(zip("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split(),
    "ALABAMA ALASKA ARIZONA ARKANSAS CALIFORNIA COLORADO CONNECTICUT DELAWARE FLORIDA GEORGIA HAWAII IDAHO ILLINOIS INDIANA IOWA KANSAS KENTUCKY LOUISIANA MAINE MARYLAND MASSACHUSETTS MICHIGAN MINNESOTA MISSISSIPPI MISSOURI MONTANA NEBRASKA NEVADA NEW_HAMPSHIRE NEW_JERSEY NEW_MEXICO NEW_YORK NORTH_CAROLINA NORTH_DAKOTA OHIO OKLAHOMA OREGON PENNSYLVANIA RHODE_ISLAND SOUTH_CAROLINA SOUTH_DAKOTA TENNESSEE TEXAS UTAH VERMONT VIRGINIA WASHINGTON WEST_VIRGINIA WISCONSIN WYOMING".split()))


def states(value, country):
    """US states as sorted full names, so US-PA and PENNSYLVANIA agree. Other places are unchanged."""
    if country != "United States" or not isinstance(value, str):
        return value if isinstance(value, str) else None
    names = {STATES.get(x.strip().upper().removeprefix("US-"), x.strip().upper()).replace("_", " ") for x in value.split(",") if x.strip()}
    return ", ".join(sorted(names)) or None


def says_abandoned(name):
    """The project name itself says abandoned mine or AMM. Others may be abandoned mines too."""
    return bool(re.search(r"abandon|\bAMM\b", str(name), re.I))


def topic(type_, methodology):
    """ERW / MINE_METHANE tag. Mine methane covers active and abandoned mines together."""
    if type_ == "Enhanced Rock Weathering":
        return "ERW"
    if type_ == "Mine Methane Capture":
        return "MINE_METHANE"
    return None


def normalise(raw):
    """Return (projects, annual). Raise ValueError when the layout or totals are not as expected."""
    raw = raw.copy()
    raw.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in raw.columns]
    missing = [c for c in KEEP if c not in raw.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    raw = raw[raw["Project ID"].notna()]
    if raw["Project ID"].duplicated().any():
        raise ValueError("duplicate project ids")
    p = raw[list(KEEP)].rename(columns=KEEP).reset_index(drop=True)
    if ((p.issued - p.retired_or_cancelled - p.remaining).abs() > 1).any():
        raise ValueError("issued - retired - remaining does not balance")
    p["topic"] = [topic(t, m) for t, m in zip(p.type, p.methodology)]
    p["state"] = [states(s, c) for s, c in zip(p.state, p.country)]
    p["named_abandoned"] = [t == "MINE_METHANE" and says_abandoned(x) for t, x in zip(p.topic, p.name)]
    # The sheet repeats the year columns: vintage, retired (.1), remaining (.2), issuance year (.3).
    parts = []
    for suffix, event, total in ((".1", "retired_or_cancelled", "retired_or_cancelled"), (".3", "issued", "issued")):
        cols = [y + suffix for y in YEARS if y + suffix in raw.columns]
        if not cols:
            raise ValueError(f"no year columns for {event}")
        block = raw[["Project ID"] + cols].melt("Project ID", var_name="year", value_name="quantity")
        block["year"] = block.year.str[:4].astype(int)
        block["quantity"] = pd.to_numeric(block.quantity, errors="coerce")
        block = block[block.quantity.fillna(0) != 0].assign(event=event)
        parts.append(block.rename(columns={"Project ID": "project_id"}))
    return p, pd.concat(parts, ignore_index=True)[["project_id", "event", "year", "quantity"]]


def read(path):
    return normalise(pd.read_excel(path, sheet_name="PROJECTS", header=3))


def meta(path):
    """Version and data-through date as printed on the READ FIRST sheet."""
    text = " ".join(str(v) for v in pd.read_excel(path, sheet_name="READ FIRST", header=None).stack())
    v = re.search(r"Database - (v[\w-]+)", text)
    d = re.search(r"retirements through (\w+ \d+, \d{4})", text)
    if not v or not d:
        raise ValueError("version or data-through date not found")
    return v.group(1), pd.to_datetime(d.group(1)).date()
