"""Local screens for Carbon Intelligence. Start with start.bat, or: streamlit run app.py"""
import datetime as dt
import os
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from carbon_intelligence import brief, store, views

DB = Path(os.environ.get("CARBON_DB", Path(__file__).parent / "data" / "carbon.duckdb"))
BLUE, ORANGE, GREY = "#257de0", "#f47230", "#8a8a8a"
st.set_page_config(page_title="Carbon Intelligence", layout="wide")
zh = st.sidebar.radio("Language / 语言", ["中文", "English"], horizontal=True) == "中文"


def t(cn, en):
    return cn if zh else en


st.sidebar.title("Carbon Intelligence")
if not DB.exists():
    st.error(t(f"找不到数据库：{DB}。请先导入数据，或双击 start-demo.bat 试用虚构数据，见 README。", f"No database at {DB}. Import data first, or double-click start-demo.bat to try invented data; see the README."))
    st.stop()
con = views.connect(DB)
DEMO = store.is_demo(con)
TODAY = dt.date.fromisoformat(os.environ.get("CARBON_TODAY") or store.today(con).isoformat())  # set only in tests
PAGES = {"overview": t("总览", "Overview"), "supply": t("供给", "Supply"), "prices": t("价格", "Prices"),
         "policy": t("政策", "Policy"), "evidence": t("证据与数据状态", "Evidence and data status"), "report": t("周报", "Report")}
page = st.sidebar.radio(t("页面", "Page"), list(PAGES), format_func=PAGES.get)
private = st.sidebar.toggle(t("显示 EUA（仅供个人）", "Show EUA (personal use)"), value=False,
                            help=t("EEX 只允许个人、非商业使用。不要截图或转发。", "EEX allows personal, non-commercial use only. Do not share."))
st.sidebar.caption(t("仅供研究，不构成投资建议。", "Research only. Not investment advice."))


def latest(source):
    try:
        return store.latest(con, source)
    except LookupError:
        return None


def need(source):
    s = latest(source)
    if not s:
        st.info(t("还没有导入这项数据。", "This data has not been imported yet."))
    return s


def source_line(source, snap):
    st.caption(f"{t('来源', 'Source')}: [{views.cite(con, source, snap)}]({snap['url']}) · {t('数据截至', 'data through')} {snap['data_through']}")


def num(v):
    return f"{v:,.0f}"


def show(fig, key, y):
    fig.update_layout(height=340, margin=dict(l=10, r=10, t=30, b=10), hovermode="x unified", bargap=0.25, bargroupgap=0.08,
                      legend=dict(orientation="h", y=1.12, x=0), yaxis=dict(title=y, rangemode="tozero", gridcolor="#e6e6e6"), xaxis=dict(showgrid=False))
    st.plotly_chart(fig, width="stretch", key=key, config={"displayModeBar": False})


def price_chart(df, key):
    fig = go.Figure()
    fig.add_scatter(x=df.auction_date, y=df.settlement_usd, name=t("结算价", "Settlement price"), mode="lines+markers", line=dict(color=BLUE, width=2), marker=dict(size=8), hovertemplate="%{y:.2f}")
    fig.add_scatter(x=df.auction_date, y=df.reserve_usd, name=t("底价", "Reserve price"), mode="lines", line=dict(color=GREY, width=2, dash="dot", shape="hv"), hovertemplate="%{y:.2f}")
    show(fig, key, t("美元/份配额", "USD per allowance"))


st.title(PAGES[page])
if DEMO:
    st.warning(t("虚构示例数据：项目、价格和政策都是编造的，只用来试用本工具，不要引用。", "Invented sample data. The projects, prices and policies are made up to try the tool. Do not quote them."))

if page == "overview":
    a = views.auctions(con)
    if len(a) and (snap := latest("S03")):
        last, prev = a.iloc[-1], a.iloc[-2] if len(a) > 1 else None
        st.subheader(t("加州和魁北克配额拍卖", "California and Quebec allowance auctions"))
        c = st.columns(3)
        c[0].metric(t(f"第 {last.auction} 次结算价", f"Auction {last.auction} settlement"), f"${last.settlement_usd:.2f}",
                    f"{last.settlement_usd - prev.settlement_usd:+.2f} {t('较上次', 'from the last auction')}" if prev is not None else None, delta_color="off")
        c[1].metric(t("底价", "Reserve price"), f"${last.reserve_usd:.2f}")
        c[2].metric(t("售出配额", "Allowances sold"), num(last.sold))
        price_chart(a, "ov_price")
        source_line("S03", snap)
    if snap := need("S01"):
        st.subheader(t("自愿碳信用供给", "Voluntary credit supply"))
        c = st.columns(3)
        for col, (label, f) in zip(c, ((t("全部六个登记处", "All six registries"), {}), ("ERW", {"topic": "ERW"}), (t("矿井甲烷（含在产矿）", "Mine methane (active and abandoned)"), {"topic": "MINE_METHANE"}))):
            x = views.totals(con, f)
            col.metric(label, t(f"{num(x['projects'])} 个项目", f"{num(x['projects'])} projects"))
            col.caption(t(f"签发 {num(x['issued'])}，注销或取消 {num(x['retired_or_cancelled'])}；美国 {num(x['us_projects'])} 个",
                          f"{num(x['issued'])} issued, {num(x['retired_or_cancelled'])} retired or cancelled; {num(x['us_projects'])} in the US"))
        source_line("S01", snap)
        mm = views.overlap(con, {"topic": "MINE_METHANE"})
        if mm[0]:
            st.caption(t(f"矿井甲烷有 {num(mm[0])} 个项目的签发量可能重复计算，约 {num(mm[1])}，未扣除。", f"Mine methane: {num(mm[0])} projects may be counted twice, by about {num(mm[1])} credits. Not adjusted."))
        st.caption(t("Isometric 的签发量已扣除缓冲池，低于其网页上的总数。", "Isometric figures leave out buffer credits, so they are lower than the totals on its site."))
        st.caption(t("不含 Puro.earth。注销或取消代表过去的使用，不等于购买量或当前需求。", "Puro.earth is not included. Retired or cancelled credits show past use, not purchases or current demand."))

elif page == "supply":
    if snap := need("S01"):
        topics = {None: t("全部", "All"), "ERW": "ERW", "MINE_METHANE": t("矿井甲烷", "Mine methane")}
        r1 = st.columns([1, 1, 1, 1])
        f = {"topic": r1[0].selectbox(t("专题", "Topic"), list(topics), format_func=topics.get),
             "registry": r1[1].multiselect(t("登记处", "Registry"), views.choices(con, "registry"), placeholder=t("全部", "All")),
             "country": r1[2].multiselect(t("国家", "Country"), views.choices(con, "country"), placeholder=t("全部", "All")),
             "state": r1[3].multiselect(t("美国州", "US state"), views.choices(con, "state"), placeholder=t("全部", "All"))}
        r2 = st.columns([2, 1, 1])
        f["type"] = r2[0].multiselect(t("项目类型", "Project type"), views.choices(con, "type"), placeholder=t("全部", "All"))
        f["text"] = r2[1].text_input(t("名称或编号", "Name or ID"))
        f["abandoned"] = r2[2].checkbox(t("只看名称写明废弃矿的项目", "Only names that say abandoned mine"), help=t("只是下限：数据源没有标注其余废弃矿。", "A minimum: the source does not mark other abandoned mines."))
        x = views.totals(con, f)
        c = st.columns(3)
        c[0].metric(t("项目数", "Projects"), num(x["projects"]))
        c[1].metric(t("签发", "Issued"), num(x["issued"]))
        c[2].metric(t("注销或取消", "Retired or cancelled"), num(x["retired_or_cancelled"]))
        twice = views.overlap(con, f)
        if twice[0]:
            st.warning(t(f"其中 {num(twice[0])} 个项目的签发量可能被重复计算，约 {num(twice[1])}。原因：信用转入加州项目时，来源把登记处和加州两边的签发都算了进去。上面的数字没有扣除。",
                         f"Issued credits may be counted twice for {num(twice[0])} of these projects, by about {num(twice[1])}. The source adds both the registry and the California credits while a move to California is under way. The figures above are not adjusted."))
        if not x["projects"]:
            st.info(t("没有符合条件的项目。", "No projects match these filters."))
        else:
            y = views.by_year(con, f)
            fig = go.Figure()
            for event, label, color in (("issued", t("签发", "Issued"), BLUE), ("retired_or_cancelled", t("注销或取消", "Retired or cancelled"), ORANGE)):
                d = y[y.event == event]
                fig.add_bar(x=d.year, y=d.quantity, name=label, marker=dict(color=color, cornerradius=4), hovertemplate="%{y:,.0f}")
            st.markdown(t(f"**每年签发与注销或取消**（{snap['data_through'].year} 年只到 {snap['data_through']}）", f"**Issued and retired or cancelled by year** ({snap['data_through'].year} runs to {snap['data_through']})"))
            show(fig, "years", t("吨 CO₂e", "tonnes CO₂e"))
            m = views.retired_by_month(con, f)
            if len(m):
                fig = go.Figure(go.Bar(x=m.month, y=m.quantity, marker=dict(color=ORANGE, cornerradius=4), hovertemplate="%{y:,.0f}"))
                st.markdown(t("**近 24 个月的注销量**（不含取消，例如转为加州合规信用的部分）", "**Retired by month, last 24 months** (cancelled credits, such as those moved to California offsets, are left out)"))
                show(fig, "months", t("吨 CO₂e", "tonnes CO₂e"))
            p = views.projects(con, f)
            st.dataframe(p, width="stretch", hide_index=True, column_config={
                "project_id": t("编号", "ID"), "name": t("名称", "Name"), "registry": t("登记处", "Registry"), "status": t("状态", "Status"), "type": t("类型", "Type"),
                "reduction_removal": t("减排或移除", "Reduction or removal"), "methodology": t("方法学", "Methodology"), "country": t("国家", "Country"), "state": t("州/省", "State"),
                "named_abandoned": t("名称写明废弃矿", "Named abandoned mine"), "issued": st.column_config.NumberColumn(t("签发", "Issued"), format="localized"),
                "maybe_counted_twice": st.column_config.NumberColumn(t("可能重复计算", "Maybe counted twice"), format="localized"),
                "retired_or_cancelled": st.column_config.NumberColumn(t("注销或取消", "Retired or cancelled"), format="localized"), "remaining": st.column_config.NumberColumn(t("未注销（不等于可售）", "Not retired (not the same as for sale)"), format="localized")})
            st.download_button(t("下载 CSV（含来源）", "Download CSV with sources"), views.csv(p, views.cite(con, "S01", snap), snap), "projects.csv", "text/csv")
        source_line("S01", snap)

elif page == "prices":
    if snap := need("S03"):
        kinds = {"current": t("当期拍卖", "Current auction"), "advance": t("未来年份拍卖", "Advance auction")}
        kind = st.radio(t("拍卖类型", "Auction type"), list(kinds), format_func=kinds.get, horizontal=True)
        a = views.auctions(con, kind)
        st.subheader(t("加州和魁北克联合拍卖", "California and Quebec joint auctions"))
        price_chart(a, "prices")
        table = a[["auction", "auction_date", "settlement_usd", "settlement_cad", "reserve_usd", "sold", "url"]].iloc[::-1]
        st.dataframe(table, width="stretch", hide_index=True, column_config={
            "auction": t("拍卖次数", "Auction"), "auction_date": st.column_config.DateColumn(t("日期", "Date"), format="YYYY-MM-DD"),
            "settlement_usd": st.column_config.NumberColumn(t("结算价 USD", "Settlement USD"), format="%.2f"), "settlement_cad": st.column_config.NumberColumn(t("结算价 CAD", "Settlement CAD"), format="%.2f"),
            "reserve_usd": st.column_config.NumberColumn(t("底价 USD", "Reserve USD"), format="%.2f"), "sold": st.column_config.NumberColumn(t("售出", "Sold"), format="localized"),
            "url": st.column_config.LinkColumn(t("官方报告", "Official report"), display_text=t("打开", "Open"))})
        st.download_button(t("下载 CSV（含来源）", "Download CSV with sources"), views.csv(table, views.cite(con, "S03", snap), snap), f"auctions_{kind}.csv", "text/csv")
        source_line("S03", snap)
    if private and (snap := need("S04")):
        st.subheader(t("欧盟配额（EUA）一级拍卖：仅供个人", "EU allowance (EUA) primary auctions: personal use only"))
        st.warning(t("不要截图、转发或用于工作。EEX 只允许个人、非商业使用。", "Do not share or use for work. EEX allows personal, non-commercial use only."))
        e = views.eua(con)
        e = e[(e.status == "successful") & (e.contract == "T3PA")]
        fig = go.Figure(go.Scatter(x=e.auction_date, y=e.price_eur, mode="lines", line=dict(color=BLUE, width=2), hovertemplate="%{y:.2f}"))
        show(fig, "eua", t("欧元/吨", "EUR per tonne"))
        source_line("S04", snap)
        st.caption(t("与加州配额是不同商品，币种也不同，不能直接比较。", "A different product and currency from California allowances. Do not compare them directly."))

elif page == "policy":
    if need("POLICY"):
        names = {"proposed": t("提案", "Proposed"), "adopted": t("已通过", "Adopted"), "effective": t("已生效", "In effect"), "repealed": t("已废止", "Repealed"), "interim": t("临时", "Interim"), "unknown": t("未知", "Unknown")}
        p = views.policies(con)
        where = st.multiselect(t("辖区", "Jurisdiction"), sorted(p.jurisdiction.unique()), placeholder=t("全部", "All"))
        for r in p.itertuples():
            if where and r.jurisdiction not in where:
                continue
            with st.container(border=True):
                st.markdown(f"**{r.jurisdiction}: {r.title}**")
                day = f" · {r.event_date:%Y-%m-%d}" if r.event_date is not None and r.event_date == r.event_date else ""
                st.markdown(f"{names[r.status]}{day} · {t('已复核', 'Reviewed') if r.reviewed else t('待复核', 'Not yet reviewed')}")
                st.write(r.summary)
                st.caption(f"{t('来源', 'Source')}: [{r.source}]({r.url}) · {t('一手', 'primary') if r.source_type == 'primary' else t('二手', 'secondary')} · {t('查看日期', 'seen')} {r.observed_at:%Y-%m-%d}")

elif page == "evidence":
    st.subheader(t("数据状态", "Data status"))
    words = {"ok": t("✓ 正常", "✓ OK"), "stale": t("⚠ 可能过期", "⚠ May be out of date"), "missing": t("✗ 没有数据", "✗ No data")}
    rows = []
    for s, (name, days) in views.SOURCES.items():
        if s == "S04" and not private:
            continue
        snap = latest(s)
        rows.append({t("来源", "Source"): name + t("（虚构）", " (invented)") * DEMO, t("状态", "Status"): words[store.health(con, s, days, TODAY)], t("版本", "Version"): snap["version"] if snap else "", t("数据截至", "Data through"): str(snap["data_through"]) if snap else ""})
    st.dataframe(rows, width="stretch", hide_index=True)
    bad = views.failures(con)
    if len(bad):
        st.warning(t("这些文件最近一次导入失败，原有数据没有改变：", "The last import of these files failed. Existing data was not changed:"))
        st.dataframe(bad, width="stretch", hide_index=True)
    st.subheader(t("周报中每个数字的证据", "Evidence for each figure in the report"))
    if latest("S01") and latest("S03"):
        ev = brief.build(con, TODAY)[1]
        pick = st.selectbox(t("选择一条", "Choose one"), ev, format_func=lambda r: f"{r['id']}  {r['claim']}")
        st.markdown(f"- {t('数字', 'Figures')}: `{pick['figures'] or '-'}`\n- {t('数据日期', 'As of')}: {pick['as_of']}\n- {t('来源', 'Source')}: [{pick['source']}]({pick['url']})\n- {t('来源类型', 'Source type')}: {pick['type']}\n- {t('查看日期', 'Accessed')}: {pick['accessed']}")
    with st.expander(t("全部已导入文件", "All imported files")):
        x = views.snapshots(con)
        st.dataframe(x if private else x[x.source_id != "S04"], width="stretch", hide_index=True)

else:
    if latest("S01") and latest("S03"):
        use = private and latest("S04") is not None
        try:
            text, _ = brief.checked(con, TODAY, use)
        except ValueError as e:
            st.error(t(f"证据检查没有通过，周报不显示：{e}", f"The evidence check failed, so the report is not shown: {e}"))
            st.stop()
        if use:
            st.warning(t("这份含 EUA 数据，仅供个人，不要转发。", "This version holds EUA data. Personal use only; do not share."))
        st.download_button(t("下载 Markdown", "Download Markdown"), text.encode("utf-8"), "private_brief.md" if use else "brief.md", "text/markdown")
        st.caption(t("自动生成的草稿（英文），发布前需要人工审核。", "Automatic draft. A person must review it before it is published."))
        with st.container(border=True):
            st.markdown(text)
    else:
        need("S01")
