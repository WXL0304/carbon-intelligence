"""Read the EEX EUA primary auction report. Private use only: never shown in the default brief."""
import pandas as pd

KEEP = {"Date": "auction_date", "Auction Name": "name", "Contract": "contract", "Status": "status", "Zone": "zone",
        "Auction Price €/tCO2": "price_eur", "Auction Volume tCO2": "volume", "Total Revenue €": "revenue_eur"}


def normalise(raw):
    raw = raw.rename(columns=lambda c: " ".join(str(c).split()))
    missing = [c for c in KEEP if c not in raw.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    d = raw[list(KEEP)].rename(columns=KEEP)
    d = d[pd.to_datetime(d.auction_date, errors="coerce").notna()].reset_index(drop=True)
    if d.empty:
        raise ValueError("no auctions found")
    d["auction_date"] = pd.to_datetime(d.auction_date).dt.date
    for c in ("price_eur", "volume", "revenue_eur"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    won = d[d.status == "successful"]
    if won[["price_eur", "volume"]].isna().any().any():
        raise ValueError("a successful auction has no price or volume")
    if ((won.price_eur * won.volume - won.revenue_eur).abs() > 1).any():
        raise ValueError("price times volume does not match revenue")
    if d.duplicated(["auction_date", "name", "contract"]).any():
        raise ValueError("duplicate auctions")
    return d


def read(path):
    return normalise(pd.read_excel(path, sheet_name=0, header=5))
