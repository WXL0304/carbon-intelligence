"""Read CARB / Quebec joint auction summary results reports (PDF)."""
import datetime as dt
import re

NUM = r"[\d,]+|-"


def sold_total(text):
    """Numbers of the first "Total Allowances ... Sold at Auction" row whose vintages add up.

    The last two numbers are the current and advance totals. A later table may repeat the row for
    older vintages only, without totals.
    """
    text = text.split("Qualified Bid Summary Statistics")[0]  # later notes repeat the same words
    # Reports from 2020 to early 2022 break these labels in different places.
    text = re.sub(r"\bTotal\nAllowances\b", "Total Allowances", text)
    text = re.sub(r"\bSold at\nAuction\b", "Sold at Auction", text)
    text = re.sub(r"^Total Allowances Sold at Auction ([\d,\- ]+)$", r"Total Allowances \1\nSold at Auction", text, flags=re.M)
    lines = [ln.strip() for ln in text.splitlines()]
    rows = []
    for end in (i for i, ln in enumerate(lines) if ln.startswith("Sold at Auction")):
        found = []
        for ln in reversed(lines[:end]):
            rest = ln.removeprefix("Total Allowances").strip()
            if re.fullmatch(r"[\d,\- ]+", rest):
                found.insert(0, rest)
            elif rest:
                break
            if ln.startswith("Total Allowances"):
                rows.append([0 if x == "-" else int(x.replace(",", "")) for x in re.findall(NUM, " ".join(found))])
                break
    if not any(len(r) >= 2 for r in rows):
        raise ValueError("allowances sold not found")
    for r in rows:
        if len(r) == 2 or len(r) > 2 and sum(r[:-2]) == r[-2]:
            return r
    raise ValueError("vintage columns do not add up to the current auction total")


def parse(text):
    """One row per auction type. Raise ValueError if any expected field is absent."""
    def need(pattern, what, flags=re.S):
        m = re.search(pattern, text, flags)
        if not m:
            raise ValueError(f"{what} not found")
        return m

    number = int(need(r"Joint Auction #(\d+)", "auction number").group(1))
    m = need(r"held a\s+joint\s+auction.{0,80}?on\s+([A-Z][a-z]+)\s+(\d{1,2}),\s+(\d{4})", "auction date")
    date = dt.datetime.strptime(" ".join(m.groups()), "%B %d %Y").date()
    money = r"\$([\d.]+)"
    price = need(rf"Settlement Price\s+{money}\s+{money}\s+{money}\s+{money}", "settlement price").groups()
    floor = need(rf"Auction Reserve Price\s+{money}\s+{money}\s+{money}\s+{money}", "reserve price").groups()
    sold = sold_total(text)
    return [
        {"auction": number, "auction_date": date, "kind": k, "instrument": "CA-QC allowance",
         "price_type": "auction settlement", "settlement_usd": float(price[i]),
         "settlement_cad": float(price[i + 1]), "reserve_usd": float(floor[i]), "sold": sold[j]}
        for k, i, j in (("current", 0, -2), ("advance", 2, -1))
    ]


def read(path):
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        return parse("\n".join(p.extract_text() or "" for p in pdf.pages))
