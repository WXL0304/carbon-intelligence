import datetime as dt
from pathlib import Path

import pandas as pd
import pytest

from carbon_intelligence import berkeley, brief, carb, demo, eex, store, views
from test_pipeline import REPORT, eua, frame, policy_file

testing = pytest.importorskip("streamlit.testing.v1")
APP = str(Path(__file__).parent.parent / "app.py")
PAGES = ["overview", "supply", "prices", "policy", "evidence", "report"]


@pytest.fixture
def db(tmp_path, monkeypatch):
    """A small database of invented figures."""
    path = tmp_path / "t.duckdb"
    con = store.connect(path)
    raw = pd.concat([frame(), frame(**{"Project ID": "X2", "Project Name": "=Old AMM", "Type": "Mine Methane Capture", "State": "US-KY"})])
    monkeypatch.setattr(berkeley, "meta", lambda p: ("v2030-10", dt.date(2030, 10, 31)))
    monkeypatch.setattr(berkeley, "read", lambda p: berkeley.normalise(raw))
    monkeypatch.setattr(carb, "read", lambda p: carb.parse(REPORT))
    monkeypatch.setattr(eex, "read", lambda p: eex.normalise(eua()))
    for s in ("S01", "S03", "S04"):
        f = tmp_path / s
        f.write_text(s)
        assert store.ingest(con, s, f, "https://example.org/" + s, dt.date(2030, 12, 1)) == "imported"
    assert store.ingest(con, "POLICY", policy_file(tmp_path), "https://example.org/p", dt.date(2030, 12, 1)) == "imported"
    con.close()
    monkeypatch.setenv("CARBON_DB", str(path))
    monkeypatch.setenv("CARBON_TODAY", "2030-12-20")
    return path


def words(at):
    return " ".join(str(e.value) for k in ("markdown", "caption", "title", "subheader", "warning", "metric") for e in getattr(at, k))


def run(page, language="中文", private=False):
    at = testing.AppTest.from_file(APP, default_timeout=30).run()
    at.sidebar.radio[0].set_value(language).run()
    at.sidebar.radio[1].set_value(page).run()
    if private:
        at.sidebar.toggle[0].set_value(True).run()
    assert not at.exception, at.exception
    return at


@pytest.mark.parametrize("language", ["中文", "English"])
@pytest.mark.parametrize("page", PAGES)
def test_every_page_opens(db, page, language):
    assert not run(page, language).error


@pytest.mark.parametrize("page", PAGES)
def test_eua_is_hidden_unless_switched_on(db, page):
    at = run(page)
    assert "77.77" not in words(at) and not any("EEX" in d.value.to_string() for d in at.dataframe)


def test_eua_report_is_marked_private(db):
    at = run("report", private=True)
    assert "77.77" in words(at) and at.warning


def test_report_without_evidence_is_not_shown(db, monkeypatch):
    from carbon_intelligence import brief
    real = brief.build
    monkeypatch.setattr(brief, "build", lambda c, t, p=False: (real(c, t, p)[0] + "\nPrice was 12.34.\n", real(c, t, p)[1]))
    at = run("report")
    assert at.error and "12.34" not in words(at)


def test_topic_filter_changes_the_totals(db):
    at = run("supply")
    assert at.metric[0].value == "2"
    at.selectbox[0].set_value("MINE_METHANE").run()
    assert at.metric[0].value == "1"


def test_missing_database_is_explained(tmp_path, monkeypatch):
    monkeypatch.setenv("CARBON_DB", str(tmp_path / "none.duckdb"))
    at = testing.AppTest.from_file(APP, default_timeout=30).run()
    assert at.error and not at.exception


def test_filters_table_and_chart_agree(db):
    con = views.connect(db)
    for f in ({}, {"topic": "ERW"}, {"state": ["KENTUCKY"]}, {"abandoned": True}, {"text": "x2"}):
        x, y, p = views.totals(con, f), views.by_year(con, f), views.projects(con, f)
        assert x["projects"] == len(p) and x["issued"] == p.issued.sum() == y[y.event == "issued"].quantity.sum()


def test_filter_text_is_not_run_as_sql(db):
    assert views.totals(views.connect(db), {"text": "' OR 1=1 --"})["projects"] == 0


def test_csv_has_sources_and_no_formulas(db):
    con = views.connect(db)
    snap = store.latest(con, "S01")
    text = views.csv(views.projects(con, {}), views.cite(con, "S01", snap), snap).decode("utf-8-sig")
    assert "CC BY 4.0" in text and "'=Old AMM" in text and ",=Old" not in text


def test_screens_cannot_change_the_data(db):
    with pytest.raises(Exception, match="read-only"):
        views.connect(db).execute("DELETE FROM projects")


# Invented sample
@pytest.fixture
def sample(tmp_path, monkeypatch):
    path = demo.build(tmp_path / "demo.duckdb")
    monkeypatch.setenv("CARBON_DB", str(path))
    monkeypatch.delenv("CARBON_TODAY", raising=False)
    return path


@pytest.mark.parametrize("language", ["中文", "English"])
@pytest.mark.parametrize("page", PAGES)
def test_sample_opens_every_page_and_says_it_is_invented(sample, page, language):
    at = run(page, language)
    assert not at.error and not at.info
    assert any(("虚构示例数据" if language == "中文" else "Invented sample data") in w.value for w in at.warning)


def test_sample_never_names_a_real_source(sample, tmp_path):
    con = views.connect(sample)
    text = brief.write(con, tmp_path, store.today(con)).read_text(encoding="utf-8")
    ledger = (tmp_path / "evidence.csv").read_text(encoding="utf-8")
    assert "Every project, price and policy below is made up" in text
    assert not any(x in ledger for x in ("Berkeley", "CARB", "MELCCFP"))
    table = views.csv(views.projects(con, {}), views.cite(con, "S01", store.latest(con, "S01")), store.latest(con, "S01")).decode("utf-8-sig")
    assert "Invented sample" in table and "Berkeley" not in table


def test_sample_can_be_made_again(sample):
    demo.build(sample)
    assert views.totals(views.connect(sample), {})["projects"] == len(demo.PROJECTS)


def test_sample_never_replaces_other_data(db):
    with pytest.raises(ValueError, match="other data"):
        demo.build(db)
    assert views.totals(views.connect(db), {})["projects"] == 2


def test_real_files_are_not_added_to_the_sample(sample, tmp_path):
    con = store.connect(sample)
    assert store.ingest(con, "POLICY", policy_file(tmp_path), "https://example.org/p") == "rejected"
    assert "invented sample" in con.execute("SELECT detail FROM runs").fetchone()[0]


def test_real_data_is_not_called_invented(db):
    con = views.connect(db)
    assert not store.is_demo(con) and "Berkeley" in views.cite(con, "S01", store.latest(con, "S01"))
