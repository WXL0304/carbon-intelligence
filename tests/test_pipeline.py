import datetime as dt
from pathlib import Path

import pandas as pd
import pytest

from carbon_intelligence import berkeley, brief, carb, check_evidence, eex, policy, reconcile, registry, store, updates

# Invented figures in the layout of the real report. Not market data.
REPORT = """November 2030 Joint Auction #99
CARB and MELCCFP held a joint auction of greenhouse gas (GHG) allowances2 on November
20, 2030. The auction included
Table 2: Allowances Sold in the November 2030 Joint Auction #99
Total Allowances
100 2,000 2,100 300
Sold at Auction
Auction Reserve Price $20.00 $27.00 $20.00 $27.00
Settlement Price $31.50 $42.50 $30.25 $40.80
"""


def frame(**change):
    row = {"Project ID": "X1", "Project Name": "Test", "Voluntary Registry": "ISO", "Voluntary Status": "Registered",
           "Scope": "s", "Type": "Enhanced Rock Weathering", "Reduction / Removal": "Removal",
           "Methodology / Protocol": "m", "Country": "United States", "State": "IN", "Total Credits \nIssued": 100.0,
           "Total Credits \nRetired": 40.0, "Total Credits Remaining": 60.0,
           "2024": 100.0, "2024.1": 0.0, "2025.1": 40.0, "2024.2": 60.0, "2025.3": 100.0}
    row.update(change)
    return pd.DataFrame([row])


@pytest.fixture
def con():
    return store.connect()


@pytest.fixture
def loaded(con, tmp_path, monkeypatch):
    load_auction(con, tmp_path, monkeypatch)
    f = tmp_path / "b.xlsx"
    f.write_bytes(b"berkeley")
    monkeypatch.setattr(berkeley, "meta", lambda p: ("v2030-10", dt.date(2030, 10, 31)))
    monkeypatch.setattr(berkeley, "read", lambda p: berkeley.normalise(frame()))
    assert store.ingest(con, "S01", f, "https://example.org/b", dt.date(2030, 12, 1)) == "imported"
    return con


def load_auction(con, tmp_path, monkeypatch, text=REPORT, name="a.pdf"):
    f = tmp_path / name
    f.write_text(text)
    monkeypatch.setattr(carb, "read", lambda p: carb.parse(open(p).read()))
    return store.ingest(con, "S03", f, "https://example.org/a", dt.date(2030, 12, 1))


# CARB reports
def test_current_auction_values():
    r = carb.parse(REPORT)[0]
    assert (r["auction"], r["auction_date"], r["settlement_usd"], r["sold"]) == (99, dt.date(2030, 11, 20), 31.50, 2100)


def test_advance_auction_is_kept_apart():
    r = carb.parse(REPORT)[1]
    assert (r["kind"], r["settlement_usd"], r["sold"]) == ("advance", 30.25, 300)


def test_usd_and_cad_are_not_mixed():
    assert carb.parse(REPORT)[0]["settlement_cad"] == 42.50


def test_older_line_break_in_date():
    assert carb.parse(REPORT.replace("held a joint", "held a\njoint"))[0]["auction_date"].year == 2030


def test_dash_means_zero_sold():
    assert carb.parse(REPORT.replace("2,100 300", "2,100 -"))[1]["sold"] == 0


@pytest.mark.parametrize("cut,what", [("Settlement Price", "settlement"), ("Joint Auction #", "auction number"),
                                      ("Auction Reserve Price", "reserve"), ("Sold at Auction", "sold"), ("held a joint", "date")])
def test_missing_field_stops_the_import(cut, what):
    with pytest.raises(ValueError, match=what):
        carb.parse(REPORT.replace(cut, "XX"))


def test_vintages_must_add_up():
    with pytest.raises(ValueError, match="add up"):
        carb.parse(REPORT.replace("2,100 300", "2,101 300"))


# Berkeley database
def test_totals_and_years():
    p, y = berkeley.normalise(frame())
    assert p.issued[0] == 100 and set(map(tuple, y[["event", "year", "quantity"]].values)) == {("retired_or_cancelled", 2025, 40.0), ("issued", 2025, 100.0)}


def test_vintage_year_is_not_used_as_issuance_year():
    _, y = berkeley.normalise(frame())
    assert 2024 not in set(y[y.event == "issued"].year)


def test_renamed_column_is_rejected():
    with pytest.raises(ValueError, match="missing columns"):
        berkeley.normalise(frame().rename(columns={"Country": "Nation"}))


def test_duplicate_project_is_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        berkeley.normalise(pd.concat([frame(), frame()]))


def test_unbalanced_totals_are_rejected():
    with pytest.raises(ValueError, match="balance"):
        berkeley.normalise(frame(**{"Total Credits Remaining": 10.0}))


def test_blank_rows_are_dropped():
    assert len(berkeley.normalise(pd.concat([frame(), frame(**{"Project ID": None})]))[0]) == 1


def test_building_weatherization_is_not_erw():
    assert berkeley.topic("Weatherization", "VM0008 Weatherization") is None
    assert berkeley.topic("Enhanced Rock Weathering", "") == "ERW"


# Storage
def test_repeat_import_adds_nothing(con, tmp_path, monkeypatch):
    assert load_auction(con, tmp_path, monkeypatch) == "imported"
    assert load_auction(con, tmp_path, monkeypatch) == "unchanged"
    assert con.execute("SELECT count(*) FROM auctions").fetchone()[0] == 2


def test_failed_import_keeps_old_data_and_logs_why(con, tmp_path, monkeypatch):
    load_auction(con, tmp_path, monkeypatch)
    assert load_auction(con, tmp_path, monkeypatch, "changed layout", "b.pdf") == "rejected"
    assert con.execute("SELECT count(*) FROM auctions").fetchone()[0] == 2
    assert "not found" in con.execute("SELECT detail FROM runs WHERE outcome = 'rejected'").fetchone()[0]


def test_conflicting_auction_is_rolled_back(con, tmp_path, monkeypatch):
    load_auction(con, tmp_path, monkeypatch)
    assert load_auction(con, tmp_path, monkeypatch, REPORT.replace("$31.50", "$99.99"), "b.pdf") == "rejected"
    assert con.execute("SELECT count(*) FROM snapshots").fetchone()[0] == 1


def test_manual_source_has_no_importer(con, tmp_path):
    f = tmp_path / "verra.xlsx"
    f.write_bytes(b"x")
    assert store.ingest(con, "S02", f, "https://example.org") == "rejected"


def test_health_states(con, tmp_path, monkeypatch):
    assert store.health(con, "S03", 120) == "missing"
    load_auction(con, tmp_path, monkeypatch)
    assert store.health(con, "S03", 120, dt.date(2030, 12, 1)) == "ok"
    assert store.health(con, "S03", 120, dt.date(2031, 12, 1)) == "stale"


# Brief and evidence
def test_brief_passes_the_evidence_check(loaded, tmp_path):
    path = brief.write(loaded, tmp_path / "out", dt.date(2030, 12, 1))
    assert "USD 31.50" in path.read_text(encoding="utf-8")


def test_brief_is_repeatable(loaded):
    assert brief.build(loaded, dt.date(2030, 12, 1)) == brief.build(loaded, dt.date(2030, 12, 1))


def test_brief_without_evidence_is_blocked(loaded, tmp_path, monkeypatch):
    real = brief.build
    monkeypatch.setattr(brief, "build", lambda c, t, p=False: (real(c, t)[0] + "\nPrice was 12.34.\n", real(c, t)[1]))
    with pytest.raises(ValueError, match="blocked"):
        brief.write(loaded, tmp_path / "out", dt.date(2030, 12, 1))
    assert not (tmp_path / "out" / "brief.md").exists()


def test_ledger_matches_skill_columns(loaded):
    assert list(brief.build(loaded, dt.date(2030, 12, 1))[1][0]) == check_evidence.FIELDS


# EU allowances: invented figures
def eua(**change):
    row = {"Date": dt.datetime(2030, 11, 29), "Auction Name": "A", "Contract": "T3PA", "Status": "successful", "Zone": "EU",
           "Auction Price €/tCO2": 77.77, "Auction Volume tCO2": 1000.0, "Total Revenue €": 77770.0}
    row.update(change)
    return pd.DataFrame([row])


def test_eua_price_volume_revenue_must_agree():
    assert eex.normalise(eua()).price_eur[0] == 77.77
    with pytest.raises(ValueError, match="revenue"):
        eex.normalise(eua(**{"Total Revenue €": 5.0}))


def test_cancelled_eua_auction_keeps_an_empty_price():
    d = eex.normalise(eua(Status="cancelled", **{"Auction Price €/tCO2": None, "Auction Volume tCO2": None, "Total Revenue €": None}))
    assert pd.isna(d.price_eur[0])


def test_the_brief_states_the_version_of_the_code(loaded):
    import tomllib
    from carbon_intelligence import __version__
    project = tomllib.loads((Path(__file__).parent.parent / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["version"] == __version__
    assert f"Made with Carbon Intelligence v{__version__}." in brief.build(loaded, dt.date(2030, 12, 1))[0]


def test_eua_appears_only_in_the_private_brief(loaded, tmp_path, monkeypatch):
    f = tmp_path / "e.xlsx"
    f.write_bytes(b"eua")
    monkeypatch.setattr(eex, "read", lambda p: eex.normalise(eua()))
    assert store.ingest(loaded, "S04", f, "https://example.org/e", dt.date(2030, 12, 1)) == "imported"
    day = dt.date(2030, 12, 1)
    assert "77.77" not in brief.write(loaded, tmp_path / "o", day).read_text(encoding="utf-8")
    private = brief.write(loaded, tmp_path / "o", day, private=True)
    assert private.name == "private_brief.md" and "77.77" in private.read_text(encoding="utf-8")


# Reconciliation
def test_reference_reads_numbers_with_stray_spaces():
    ref = reconcile.reference("May 2020 Joint Auction #23 57,540,731 21,161,000 $16.68 8,672,250 1,763 ,000 $16 .68\n")
    assert ref[23, "current"] == (16.68, 21161000) and ref[23, "advance"] == (16.68, 1763000)


def test_reference_skips_a_number_broken_apart():
    ref = reconcile.reference("November 2018 Joint Auction #17 78,825,717 78,82 5,717 $15.31 9,401,500 9,401,500 $15.33\n")
    assert (17, "current") not in ref and ref[17, "advance"] == (15.33, 9401500)


def test_reconcile_reports_a_difference(con, tmp_path, monkeypatch):
    load_auction(con, tmp_path, monkeypatch)
    ok, bad, absent = reconcile.compare(con, {(99, "current"): (31.50, 2100), (99, "advance"): (30.00, 300)})
    assert ok == 1 and bad[0][:2] == (99, "advance") and absent == []


def test_sold_total_in_the_older_table_1_layout():
    old = REPORT.replace("Table 2: Allowances Sold in the November 2030 Joint Auction #99", "Table 1: Auction Results\nTotal Allowances\n9 9 9\nOffered for Sale")
    assert [r["sold"] for r in carb.parse(old)] == [2100, 300]


def test_sold_total_spread_over_two_lines():
    assert carb.parse(REPORT.replace("100 2,000 2,100 300", "100 2,000\n2,100 300"))[0]["sold"] == 2100


@pytest.mark.parametrize("old", ["Total\nAllowances 2,100 2,100 300\nSold at\nAuction\n", "Total Allowances Sold at Auction 2,100 2,100 300\n"])
def test_other_label_breaks_in_older_reports(old):
    text = REPORT.replace("Total Allowances\n100 2,000 2,100 300\nSold at Auction\n", old)
    assert old in text and [r["sold"] for r in carb.parse(text)] == [2100, 300]


def test_extra_table_of_older_vintages_is_ignored():
    extra = "Table 4: Older vintages\nTotal\nAllowances\n79 40 17 24\nSold at\nAuction\nAuction Reserve Price"
    assert carb.parse(REPORT.replace("Auction Reserve Price", extra, 1))[0]["sold"] == 2100


def test_similar_words_after_the_bid_statistics_are_ignored():
    text = REPORT.replace("Auction Reserve Price", "Qualified Bid Summary Statistics\nAuction Reserve Price", 1)
    assert carb.parse(text + "Total\nAllowances\n79 40\nSold at\nAuction\n")[0]["sold"] == 2100


RAW = Path(__file__).parent.parent / "data" / "raw"


@pytest.mark.skipif(not (RAW / "results_summary.pdf").exists(), reason="CARB reports are not on this computer")
def test_every_real_report_matches_the_official_summary():
    import pdfplumber
    with pdfplumber.open(RAW / "results_summary.pdf") as pdf:
        ref = reconcile.reference("\n".join(p.extract_text() for p in pdf.pages))
    reports = list(RAW.glob("*summary_results_report*.pdf"))
    assert len(reports) >= 26
    for f in reports:
        for r in carb.read(f):
            assert ref[r["auction"], r["kind"]] == (r["settlement_usd"], r["sold"]), f.name


# States and abandoned mines
def test_state_spellings_agree():
    assert berkeley.states("US-PA", "United States") == berkeley.states("PENNSYLVANIA", "United States") == "PENNSYLVANIA"
    assert berkeley.states("WEST VIRGINIA, PENNSYLVANIA", "United States") == "PENNSYLVANIA, WEST VIRGINIA"
    assert berkeley.states("PA", "Germany") == "PA"


def test_abandoned_is_set_only_for_mine_methane():
    p, _ = berkeley.normalise(frame(**{"Type": "Mine Methane Capture", "Project Name": "Test AMM Flare"}))
    q, _ = berkeley.normalise(frame(**{"Project Name": "Abandoned quarry"}))
    assert bool(p.named_abandoned[0]) and not bool(q.named_abandoned[0])


# Registry files
def vcs(**change):
    row = {"Project ID": 7.0, "Retirement Date": "2030-10-05", "Retirement QTY": 10, "Retirement Reason": None, "Beneficial Owner": "Someone"}
    row.update(change)
    return pd.DataFrame([row, row])


def test_registry_ids_match_the_main_database_and_days_add_up():
    d = registry.clean("Verra VCS Retirements", vcs())
    assert (d.project_id[0], d.quantity[0], len(d)) == ("VCS7", 20, 1)


def test_holder_names_are_not_imported():
    assert "Someone" not in registry.clean("Verra VCS Retirements", vcs()).to_string()


def test_undated_rows_are_kept_not_guessed():
    assert pd.isna(registry.clean("Verra VCS Retirements", vcs(**{"Retirement Date": None})).event_date[0])


def test_missing_quantity_is_rejected():
    with pytest.raises(ValueError, match="quantity"):
        registry.clean("Verra VCS Retirements", vcs(**{"Retirement QTY": None}))


def test_state_lists_use_the_same_project_ids():
    assert [registry.same_id(x) for x in ('ACR808', 'ACR0808', 'ACR1123', 'CAR2264', 'CAR 485')] == ['ACR0808', 'ACR0808', 'ACR1123', 'CAR2264', 'CAR485']


def test_credits_moving_to_california_are_flagged_once(con):
    from carbon_intelligence import views
    raw = pd.concat([frame(**{"Project ID": i, "Total Credits \nIssued": q, "Total Credits \nRetired": 0.0, "Total Credits Remaining": q})
                     for i, q in (("MOVING", 200.0), ("MOVED", 100.0), ("OTHER", 300.0))])
    p, _ = berkeley.normalise(raw)
    for s, t in (("a", "S01"), ("b", "S01R")):
        con.execute("INSERT INTO snapshots VALUES (?, ?, 'f', 'v', '2030-10-31', '2030-12-01', 'u')", [s, t])
    store._insert(con, "projects", p.assign(snapshot_id="a"))
    both = registry.programs(pd.Series({"MOVING": 100, "MOVED": 100, "OTHER": 300}), pd.Series({"MOVING": 100, "MOVED": 100}))
    store._insert(con, "program_credits", both.assign(snapshot_id="b"))
    assert views.overlap(con, {}) == (1, 100)
    assert dict(zip(views.projects(con, {}).project_id, views.projects(con, {}).maybe_counted_twice)) == {"MOVING": 100, "MOVED": 0, "OTHER": 0}


# Policy
def policy_file(tmp_path, **change):
    row = dict(policy_id="P1", jurisdiction="X", title="Rule", status="proposed", event_date="2030-11-01", observed_at="2030-12-01",
               summary="It is a draft.", figures="", source="X", source_type="primary", url="https://example.org/p", reviewed="no")
    row.update(change)
    f = tmp_path / "p.csv"
    pd.DataFrame([row]).to_csv(f, index=False)
    return f


@pytest.mark.parametrize("change,what", [({"status": "law"}, "unknown status"), ({"url": "http://x"}, "https"), ({"reviewed": ""}, "reviewed"),
                                         ({"event_date": "soon"}, "not a date"), ({"source_type": ""}, "primary or secondary"),
                                         ({"status": "effective", "event_date": "2031-01-01"}, "dated after")])
def test_bad_policy_rows_are_rejected(tmp_path, change, what):
    with pytest.raises(ValueError, match=what):
        policy.read(policy_file(tmp_path, **change))


def test_brief_shows_policy_status_and_that_it_is_unreviewed(loaded, tmp_path):
    assert store.ingest(loaded, "POLICY", policy_file(tmp_path), "https://example.org", dt.date(2030, 12, 1)) == "imported"
    text = brief.write(loaded, tmp_path / "o", dt.date(2030, 12, 1)).read_text(encoding="utf-8")
    assert "Status: proposed, 2030-11-01" in text and "not yet reviewed" in text


def test_policy_edited_on_the_same_day_replaces_the_old_text(loaded, tmp_path):
    from carbon_intelligence import views
    for reviewed in ("no", "yes"):
        assert store.ingest(loaded, "POLICY", policy_file(tmp_path, reviewed=reviewed), "https://example.org", dt.date(2030, 12, 1)) == "imported"
    assert list(views.policies(loaded).reviewed) == [True]
    assert "not yet reviewed" not in brief.build(loaded, dt.date(2030, 12, 1))[0]


def test_policy_number_missing_from_the_ledger_blocks_the_brief(loaded, tmp_path):
    store.ingest(loaded, "POLICY", policy_file(tmp_path, summary="It cuts 55 percent."), "https://example.org", dt.date(2030, 12, 1))
    with pytest.raises(ValueError, match="blocked"):
        brief.write(loaded, tmp_path / "o", dt.date(2030, 12, 1))


# Updates
def test_newest_item_on_a_page():
    assert updates.newest("S01", "Offsets-Database--v2030-08 Offsets-Database--v2030-10") == "2030-10"
    assert updates.newest("S03", "Joint Auction #9 Joint Auction #10") == 10
    with pytest.raises(ValueError):
        updates.newest("S03", "redesigned page")
