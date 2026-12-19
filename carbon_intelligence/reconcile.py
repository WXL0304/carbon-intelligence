"""Compare stored auctions with CARB's separate settlement price summary (results_summary.pdf)."""
import re

ROW = re.compile(r"Joint? ?t? Auction #(\d+)\s+([\d, ]+?)\s+\$\s?([\d .]+?)\s+([\d, ]+?)\s+\$\s?([\d .]+)$", re.M)


def last_number(text):
    """Allowances sold (offered, then sold). None when the PDF text broke a number apart."""
    parts = re.sub(r"\s+(?=,)|(?<=,)\s+", "", text).split()
    if len(parts) != 2 or not all(re.fullmatch(r"\d{1,3}(,\d{3})+", x) for x in parts):
        return None
    return int(parts[1].replace(",", ""))


def reference(text):
    out = {}
    for a, cur, cur_price, adv, adv_price in ROW.findall(text):
        for kind, sold, price in (("current", cur, cur_price), ("advance", adv, adv_price)):
            if last_number(sold) is not None:
                out[int(a), kind] = (float(price.replace(" ", "")), last_number(sold))
    return out


def compare(con, ref):
    """Return (matched, differences, stored rows with no reference)."""
    ok, bad, absent = 0, [], []
    for a, k, price, sold in con.execute("SELECT auction, kind, settlement_usd, sold FROM auctions ORDER BY 1, 2").fetchall():
        if (a, k) not in ref:
            absent.append((a, k))
        elif ref[a, k] == (price, sold):
            ok += 1
        else:
            bad.append((a, k, (price, sold), ref[a, k]))
    return ok, bad, absent
