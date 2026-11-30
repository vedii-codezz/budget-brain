from pathlib import Path

import pandas as pd
import streamlit as st

from agents.orchestrator import refresh_numbers, refresh_advice, run_report
from models.schemas import load_config
from utils.cache import CacheError, MerchantCache

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="BudgetBrain", layout="wide")
st.title("BudgetBrain")
state = st.session_state
try:
    config = load_config(ROOT / "config/personal.yaml")
except (OSError, ValueError):
    st.error("Configuration could not be loaded. Restore config/personal.yaml and reload.")
    st.stop()

upload = st.sidebar.file_uploader("Transaction CSV", help="Upload a UTF-8 .csv file up to 5 MiB.")
run = st.sidebar.button("Run analysis", disabled=upload is None)
sample = st.sidebar.button("Use sample data")
with st.sidebar.expander("Monthly budgets"):
    limits = {}
    for category in config.categories:
        value = st.number_input(category, min_value=0.0, value=config.budgets.get(category),
                                key=f"budget_{category}", placeholder="No budget")
        if value:
            limits[category] = value
config = config.model_copy(update={"budgets": limits})
cache = MerchantCache()
if run or sample:
    source = ROOT / "data/sample_transactions.csv" if sample else upload
    if not sample:
        upload.seek(0)
    state.report = run_report(source, config=config, cache=cache,
                              progress=lambda step: st.spinner(f"Running {step}…"))
    state.editor_version = state.get("editor_version", 0) + 1
elif state.get("report") and state.report.analysis and limits != state.get("limits"):
    refresh_numbers(state.report, config)
state.limits = limits

if st.sidebar.button("Reset my corrections"):
    state.confirm_reset = True
if state.get("confirm_reset"):
    st.sidebar.caption("Clear saved merchant corrections for all statements on this computer?")
    if st.sidebar.button("Confirm reset"):
        try:
            cache.reset_corrections()
            if state.get("report") and state.report.analysis:
                refresh_numbers(state.report, config, cache=cache)
            state.editor_version = state.get("editor_version", 0) + 1
            state.confirm_reset = False
            st.rerun()
        except CacheError as error:
            st.sidebar.error(str(error))
    if st.sidebar.button("Cancel"):
        state.confirm_reset = False
        st.rerun()

if "report" not in st.session_state:
    st.info("Upload a transaction CSV or use the sample data to get started.")
    st.stop()

pipeline = st.session_state.report
for issue in pipeline.errors:
    st.error(f"{issue.step} · {issue.message}")
for issue in pipeline.warnings:
    st.warning(f"{issue.step} · {issue.message}")
report = pipeline.analysis
if report is None:
    if pipeline.ingestion:
        st.info(f"Clean transactions: {len(pipeline.ingestion.transactions)}")
    st.stop()
overview, categories, trends, forecast_tab, advice_tab, raw_tab = st.tabs(
    ["Overview", "Categories", "Trends", "Forecast", "Advice", "Raw data"])
currency = pipeline.currency


def money(value: float) -> str:
    return f"{currency} {value:,.2f}"


with overview:
    cards = st.columns(4)
    for card, label, value in zip(cards, ["Income", "Spending", "Net", "Savings rate"],
            [money(report.total_income), money(report.total_spending), money(report.net),
             f"{report.savings_rate:.1f}%" if report.savings_rate is not None else "—"]):
        card.metric(label, value)
with categories:
    if report.by_category:
        spending = pd.DataFrame([row.model_dump() for row in report.by_category]).set_index("category")
        st.bar_chart(spending.total.rename(f"Spending ({currency})"))
        st.dataframe(spending.style.format({"total": money, "pct_of_spend": "{:.1f}%"}))
    else:
        st.info("No spending in this statement.")
    if report.budget_vs_actual:
        st.subheader(f"Budget vs actual · {report.monthly[-1].month}")
        budget = pd.DataFrame([row.model_dump() for row in report.budget_vs_actual]).set_index("category")
        st.dataframe(budget.style.apply(lambda row: ["background-color: #ffe1db; color: #402019" if row.over else ""] * len(row), axis=1)
                     .format({key: money for key in ["limit", "actual", "remaining"]}))
with trends:
    if report.monthly:
        monthly = pd.DataFrame([row.model_dump() for row in report.monthly]).set_index("month")
        st.line_chart(monthly[["income", "spending"]].rename(columns=lambda name: f"{name.title()} ({currency})"))
    if report.mom_change:
        st.subheader("Latest month vs previous calendar month")
        changes = pd.DataFrame([row.model_dump() for row in report.mom_change]).set_index("category")
        st.dataframe(changes.style.format({"change_pct": "{:.1f}%"}, na_rep="—"))

with forecast_tab:
    if pipeline.forecast and pipeline.forecast.per_category:
        st.subheader(f"Spending forecast · {report.monthly[-1].month}")
        table = pd.DataFrame([row.model_dump() for row in pipeline.forecast.per_category]).set_index("category")
        st.dataframe(table.style.apply(lambda row: ["background-color: #ffe1db; color: #402019"
            if row.overspend_risk else ""] * len(row), axis=1).format(
            {"projected_month_end": money, "projected_next_month": money}))
    else:
        st.info("No forecast available.")
with advice_tab:
    if pipeline.advice_outdated:
        st.warning("Advice is outdated because the report changed.")
    if pipeline.forecast and st.button("Regenerate advice"):
        with st.spinner("Running Advisor…"):
            refresh_advice(pipeline, config)
        st.rerun()
    if pipeline.advice and pipeline.advice.insights:
        for insight in pipeline.advice.insights:
            display = {"info": st.info, "warning": st.warning, "good": st.success}[insight.severity]
            display(f"**{insight.title}** — {insight.detail}")
    else:
        st.info("No advice available for this report.")

with raw_tab:
    rows = pd.DataFrame([t.model_dump(include={"date", "merchant", "description", "amount",
                                               "category", "category_source"})
                         for t in pipeline.transactions])
    edited = st.data_editor(rows, key=f"raw_{state.editor_version}", hide_index=True,
        disabled=[c for c in rows if c != "category"],
        column_config={"category": st.column_config.SelectboxColumn(
            "category", options=config.categories, required=True)})
    changed = edited.category.ne(rows.category)
    if changed.any():
        try:
            for index, category in edited.loc[changed, "category"].items():
                cache.correct(pipeline.transactions[index].merchant, category, config.categories)
            refresh_numbers(pipeline, config, cache=cache)
            state.editor_version += 1
            st.rerun()
        except CacheError as error:
            st.error(str(error))
