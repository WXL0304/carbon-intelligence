"""Write a draft brief and its evidence ledger in the carbon-market-research format."""
import csv
from pathlib import Path

from . import __version__, check_evidence, store, views


def n(v):
    return f"{v:,.0f}"


def build(con, today, private=False):
    b = store.latest(con, "S01")
    sid = b["snapshot_id"]
    ev, out = [], []
    demo = store.is_demo(con)

    def add(claim, figures, as_of, source, url, accessed, kind="primary"):
        source = "Invented sample data, not market data" if demo else source
        ev.append(dict(id=f"E{len(ev) + 1}", claim=claim, figures=";".join(str(f).replace(",", "") for f in figures),
                       as_of=as_of, source=source, url=url, type=kind, accessed=accessed, confidence="high" if kind == "primary" else "medium"))
        return f"[E{len(ev)}]"

    out += [f"# Carbon market brief: draft, {today}", "", f"Draft for human review. Research only, not investment advice. Made with Carbon Intelligence v{__version__}.", ""]
    if demo:
        out += ["**Invented sample data. Every project, price and policy below is made up. Do not quote it.**", ""]
    out += ["## Allowance auctions (California and Quebec)", ""]
    for a in con.execute("""SELECT a.auction, a.auction_date, a.kind, a.settlement_usd, a.reserve_usd, a.sold, s.url, s.retrieved_at
                            FROM auctions a JOIN snapshots s USING (snapshot_id)
                            WHERE a.auction = (SELECT max(auction) FROM auctions) ORDER BY a.kind DESC""").fetchall():
        ref = add(f"Joint auction {a[0]}, {a[2]} auction: settlement price, reserve price (USD) and allowances sold",
                  [a[0], f"{a[3]:.2f}", f"{a[4]:.2f}", a[5]], a[1], f"CARB and MELCCFP, joint auction {a[0]} summary results report", a[6], a[7])
        out.append(f"- {a[2].capitalize()} auction {a[0]} on {a[1]}: settled at USD {a[3]:.2f} per allowance, reserve price USD {a[4]:.2f}, {n(a[5])} sold {ref}.")
    if private:
        e = store.latest(con, "S04")
        row = con.execute("""SELECT auction_date, price_eur, volume, name FROM eua_auctions
                             WHERE snapshot_id = ? AND status = 'successful' AND contract = 'T3PA'
                             ORDER BY auction_date DESC, name LIMIT 1""", [e["snapshot_id"]]).fetchone()
        ref = add("Latest EU general allowance (T3PA) primary auction: price in EUR and volume", [f"{row[1]:.2f}", n(row[2])],
                  row[0], "EEX, EUA primary auction report", e["url"], e["retrieved_at"])
        out += ["", "## EU allowance auctions (private, do not share)", "",
                f"- Latest general allowance auction, {row[0]}: EUR {row[1]:.2f} per tonne, {n(row[2])} allowances {ref}."]
    src = f"Berkeley Carbon Trading Project, Voluntary Registry Offsets Database {b['version']}"
    out += ["", "## Voluntary registry supply", ""]
    t = con.execute("SELECT count(*), sum(issued), sum(retired_or_cancelled) FROM projects WHERE snapshot_id = ?", [sid]).fetchone()
    ref = add("Projects, credits issued and credits retired or cancelled, all six registries", [n(v) for v in t], b["data_through"], src, b["url"], b["retrieved_at"])
    out.append(f"- All six registries: {n(t[0])} projects, {n(t[1])} credits issued, {n(t[2])} retired or cancelled {ref}.")
    for tag, label in (("ERW", "Enhanced rock weathering"), ("MINE_METHANE", "Mine methane (active and abandoned mines)")):
        t = con.execute("""SELECT count(*), sum(issued), sum(retired_or_cancelled), count(*) FILTER (country = 'United States')
                           FROM projects WHERE snapshot_id = ? AND topic = ?""", [sid, tag]).fetchone()
        ref = add(f"{label}: projects, issued, retired or cancelled, projects in the United States", [n(v or 0) for v in t], b["data_through"], src, b["url"], b["retrieved_at"])
        out.append(f"- {label}: {n(t[0])} projects ({n(t[3])} in the United States), {n(t[1] or 0)} issued, {n(t[2] or 0)} retired or cancelled {ref}.")
    t = con.execute("SELECT count(*), count(*) FILTER (country = 'United States') FROM projects WHERE snapshot_id = ? AND named_abandoned", [sid]).fetchone()
    ref = add("Mine methane projects whose name says abandoned mine or AMM", [n(v) for v in t], b["data_through"], src, b["url"], b["retrieved_at"])
    out.append(f"- At least {n(t[0])} of the mine methane projects ({n(t[1])} in the United States) name an abandoned mine {ref}. The database does not mark the rest.")
    twice = views.overlap(con, {"topic": "MINE_METHANE"})
    if twice[0]:
        s = store.latest(con, "S01R")
        ref = add("Mine methane projects whose issued credits may be counted twice, and the credits", [n(v) for v in twice], s["data_through"],
                  f"Calculated from Berkeley {b['version']} and its registry files", s["url"], s["retrieved_at"])
        out.append(f"- The mine methane total may count {n(twice[1])} credits twice, in {n(twice[0])} projects {ref}. The source adds registry and California credits while a move to California is under way. The total is not adjusted.")
    try:
        r = store.latest(con, "S01R")
    except LookupError:
        r = None
    if r:
        month = r["data_through"].replace(day=1)
        rsrc = f"Berkeley Carbon Trading Project, VROD registry files {r['version']}"
        out += ["", f"## Credits retired in {month:%B %Y}", ""]
        for label, tag in (("All six registries", None), ("Enhanced rock weathering", "ERW"), ("Mine methane", "MINE_METHANE")):
            q = con.execute("""SELECT coalesce(sum(e.quantity), 0), count(DISTINCT e.project_id) FROM credit_events e
                               JOIN projects p ON p.project_id = e.project_id AND p.snapshot_id = ?
                               WHERE e.snapshot_id = ? AND e.event = 'retired' AND e.event_date BETWEEN ? AND ?
                               AND (?::TEXT IS NULL OR p.topic = ?)""", [sid, r["snapshot_id"], month, r["data_through"], tag, tag]).fetchone()
            ref = add(f"{label}: credits retired in {month:%B %Y} and number of projects", [n(q[0]), n(q[1])], r["data_through"], rsrc, r["url"], r["retrieved_at"])
            out.append(f"- {label}: {n(q[0])} credits from {n(q[1])} projects {ref}.")
    try:
        pid = store.latest(con, "POLICY")["snapshot_id"]
    except LookupError:
        pid = None
    if pid:
        out += ["", "## Policy", ""]
        for j, title, status, day, seen, text, figs, source, kind, url, ok in con.execute("""SELECT jurisdiction, title, status, event_date, observed_at, summary, figures, source, source_type, url, reviewed
                FROM policy_events WHERE snapshot_id = ? ORDER BY event_date DESC NULLS LAST, policy_id""", [pid]).fetchall():
            ref = add(f"{title}: {status}", [f for f in figs.split(";") if f], day or seen, source, url, seen, kind)
            out.append(f"- **{j}: {title}.** Status: {status}{f', {day}' if day else ''}. {text} {ref}{'' if ok else ' (not yet reviewed)'}")
    if demo:
        return "\n".join(out + ["", "## Limits", "", "- Everything above is invented, so nothing here describes a real market.", ""]), ev
    out += ["", "## Limits", "",
            "- Credits retired or cancelled are a sign of past use. They are not purchases or current demand.",
            "- The monthly retirement figures leave out credits cancelled when they moved to another program, such as California offsets. A few undated records are also left out.",
            "- Policy entries marked as reviewed were checked against their sources by AI, and the owner accepted the result.",
            "- Isometric figures leave out buffer credits, so they are lower than the totals on its site.",
            "- Issued minus retired is not the amount for sale.",
            "- The Berkeley database covers ACR, ART, CAR, Gold Standard, Isometric and Verra. Puro.earth is not in it.",
            "- EU allowance data is for personal, non-commercial use. Do not share this version." if private
            else "- EU allowance prices are left out because EEX limits reuse.", ""]
    return "\n".join(out), ev


def checked(con, today, private=False):
    """Build the brief and stop if any figure has no matching evidence."""
    note, ev = build(con, today, private)
    findings = check_evidence.check(note, [{k: str(v) for k, v in r.items()} for r in ev], today, 365)
    if findings:
        raise ValueError(f"brief blocked by the evidence check: {findings}")
    return note, ev


def write(con, folder, today, private=False):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    note, ev = checked(con, today, private)
    stem = "private_" if private else ""
    (folder / f"{stem}brief.md").write_text(note, encoding="utf-8")
    with open(folder / f"{stem}evidence.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, check_evidence.FIELDS)
        w.writeheader()
        w.writerows(ev)
    return folder / f"{stem}brief.md"
