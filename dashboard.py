"""Interactive Streamlit Dashboard + AI Agent for the Egyptian Stock Exchange (EGX)."""

from __future__ import annotations

import sys
from pathlib import Path

_APP_DIR = str(Path(__file__).resolve().parent)
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

import pandas as pd
import plotly.express as px
import streamlit as st

from agent import EGXAgent
from egx_api import fetch_all_egx_stocks, fetch_stocks_by_symbols
from storage import DEFAULT_CSV_PATH, get_latest_snapshot, load_csv_data, save_stocks_to_csv

POPULAR_EGX_SAMPLE = ["COMI", "TMGH", "SWDY", "FWRY", "ETEL", "HRHO", "ABUK", "PHDC"]

st.set_page_config(
    page_title="EGX AI Agent & Dashboard",
    page_icon="📈",
    layout="wide",
)


def _format_signed(value: float, suffix: str = "") -> str:
    sign = "+" if value > 0 else ""
    return f"{sign}{value:,.2f}{suffix}"


def _run_agent_query(prompt: str, api_key: str) -> None:
    """Execute an agent query, append to chat history, and surface results."""
    agent = EGXAgent(csv_path=DEFAULT_CSV_PATH, gemini_api_key=api_key or None)
    st.session_state.chat_history.append({"role": "user", "content": prompt})
    with st.spinner("EGX Agent is thinking and fetching live data..."):
        response = agent.run(prompt)
    st.session_state.chat_history.append(
        {
            "role": "assistant",
            "content": response.answer,
            "mode": response.mode,
            "trace": response.tool_trace,
        }
    )


def render_sidebar(df: pd.DataFrame) -> str:
    """Render sidebar controls, CSV export, and Power BI connection status."""
    with st.sidebar:
        st.header("EGX AI Agent Settings")
        api_key = st.text_input(
            "Gemini API Key (Optional)",
            type="password",
            help="Leave empty to use the built-in English/Arabic smart tool-calling agent.",
        )
        mode_label = "Gemini LLM Function Calling" if api_key.strip() else "Built-in Smart Agent (Offline Ready)"
        st.caption(f"Active Mode: **{mode_label}**")

        st.divider()
        st.subheader("Quick Market Snapshot")
        if st.button("Fetch Popular EGX Stocks", type="primary", width="stretch"):
            with st.spinner("Fetching live EGX quotes..."):
                stocks = fetch_stocks_by_symbols(POPULAR_EGX_SAMPLE)
                save_info = save_stocks_to_csv(stocks, csv_path=DEFAULT_CSV_PATH)
            st.success(f"Saved {save_info['saved_count']} stocks ({save_info['collection_datetime']})")
            st.rerun()

        st.divider()
        st.subheader("Power BI CSV Output")
        st.code(str(DEFAULT_CSV_PATH), language="text")
        st.metric("Saved CSV Rows", f"{len(df):,}")

        if not df.empty:
            csv_bytes = DEFAULT_CSV_PATH.read_bytes()
            st.download_button(
                label="Download Power BI CSV",
                data=csv_bytes,
                file_name="egx_stocks.csv",
                mime="text/csv",
                width="stretch",
            )

        with st.expander("How to connect to Power BI"):
            st.markdown(
                """
1. Open **Power BI Desktop**.
2. Click **Get Data → Text/CSV**.
3. Select `egx_stocks.csv` in the `data/` folder.
4. Click **Load** — dates (`Collection_Date`, `Collection_Time`), symbols, and numeric prices/volumes are pre-formatted.
5. Click **Refresh** in Power BI anytime after running the agent to update visuals.
"""
            )
    return api_key.strip()


def render_agent_and_lookup(api_key: str) -> None:
    """Render the interactive AI Agent chat and quick stock picker."""
    col_chat, col_picker = st.columns([3, 2], gap="large")

    with col_chat:
        st.subheader("AI Stock Agent (English & Arabic)")
        st.caption("Ask by company name or symbol. Every lookup automatically logs to the Power BI CSV.")

        qcols = st.columns(4)
        quick_prompts = [
            ("CIB & Talaat", "Get price of CIB and Talaat Moustafa"),
            ("فوري والسويدي", "هاتلي سعر فوري والسويدي"),
            ("Top 5 Active", "Fetch top 5 most active EGX stocks"),
            ("Top 5 Gainers", "Show top 5 gainers today"),
        ]
        triggered_prompt = None
        for idx, (label, prompt_text) in enumerate(quick_prompts):
            if qcols[idx].button(label, width="stretch", key=f"qp_{idx}"):
                triggered_prompt = prompt_text

        with st.form("agent_chat_form", clear_on_submit=True):
            user_query = st.text_input(
                "Ask the EGX Agent",
                placeholder="e.g., Price of COMI and Fawry | سعر التجاري الدولي وطلعت مصطفى",
                label_visibility="collapsed",
            )
            submitted = st.form_submit_button("Ask Agent & Save to CSV", type="primary")

        if triggered_prompt:
            _run_agent_query(triggered_prompt, api_key)
            st.rerun()
        elif submitted and user_query.strip():
            _run_agent_query(user_query.strip(), api_key)
            st.rerun()

        if st.session_state.chat_history:
            for item in reversed(st.session_state.chat_history[-6:]):
                if item["role"] == "user":
                    st.markdown(f"**You:** {item['content']}")
                else:
                    st.info(item["content"])
                    if item.get("trace"):
                        with st.expander(f"Agent Tool Calls ({item.get('mode', 'agent')})"):
                            st.json(item["trace"])

    with col_picker:
        st.subheader("Quick Stock Selector")
        st.caption("Browse all live EGX companies by symbol or name and save directly.")
        try:
            all_stocks = fetch_all_egx_stocks()
            options = {f"{s['symbol']} — {s['stock_name']}": s["symbol"] for s in all_stocks}
        except Exception as exc:
            st.error(f"Could not load EGX ticker list: {exc}")
            options = {}

        selected_labels = st.multiselect(
            "Select EGX companies",
            options=list(options.keys()),
            placeholder="Type symbol or company name (e.g., COMI, TMGH, Orascom)...",
        )
        if st.button("Fetch & Save Selected", width="stretch", disabled=not selected_labels):
            syms = [options[lbl] for lbl in selected_labels]
            with st.spinner("Fetching live EGX prices..."):
                fetched = fetch_stocks_by_symbols(syms)
                save_info = save_stocks_to_csv(fetched, csv_path=DEFAULT_CSV_PATH)
            st.success(
                f"Saved {save_info['saved_count']} stock(s) at {save_info['collection_datetime']}"
            )
            st.rerun()


def render_dashboard_analytics(df: pd.DataFrame) -> None:
    """Render KPI cards, interactive Plotly charts, and Power BI-ready table."""
    st.divider()
    st.subheader("EGX Market & Collection Dashboard")

    if df.empty:
        st.warning(
            "No stock records saved yet. Use the **AI Agent**, **Quick Stock Selector**, "
            "or **Fetch Popular EGX Stocks** in the sidebar to populate the dashboard and CSV."
        )
        return

    latest_df = get_latest_snapshot(df)

    # KPI Cards
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Stocks Tracked", f"{latest_df['Symbol'].nunique()}")
    k2.metric("Total CSV Records", f"{len(df):,}")

    top_gainer = latest_df.sort_values("Percent_Change", ascending=False).iloc[0]
    k3.metric(
        "Top Gainer (Latest)",
        f"{top_gainer['Symbol']}",
        _format_signed(float(top_gainer["Percent_Change"]), "%"),
    )

    top_vol = latest_df.sort_values("Trading_Volume", ascending=False).iloc[0]
    k4.metric(
        "Highest Volume",
        f"{top_vol['Symbol']}",
        f"{int(top_vol['Trading_Volume']):,} shares",
    )

    # Latest snapshot table + charts
    c1, c2 = st.columns(2, gap="large")
    with c1:
        chart_df = latest_df.sort_values("Current_Price", ascending=False).head(15).copy()
        chart_df["Trend"] = chart_df["Percent_Change"].apply(
            lambda x: "Gain" if x > 0 else ("Loss" if x < 0 else "Flat")
        )
        fig_price = px.bar(
            chart_df,
            x="Symbol",
            y="Current_Price",
            color="Trend",
            color_discrete_map={"Gain": "#16a34a", "Loss": "#dc2626", "Flat": "#64748b"},
            hover_data=["Stock_Name", "Daily_Change", "Percent_Change", "Trading_Volume"],
            title="Latest Stock Prices (EGP)",
        )
        fig_price.update_layout(xaxis_title="", yaxis_title="Price (EGP)", height=360)
        st.plotly_chart(fig_price)

    with c2:
        pct_df = latest_df.sort_values("Percent_Change", ascending=True).head(15).copy()
        pct_df["Direction"] = pct_df["Percent_Change"].apply(lambda x: "Up" if x >= 0 else "Down")
        fig_pct = px.bar(
            pct_df,
            x="Percent_Change",
            y="Symbol",
            orientation="h",
            color="Direction",
            color_discrete_map={"Up": "#16a34a", "Down": "#dc2626"},
            hover_data=["Stock_Name", "Current_Price", "Daily_Change"],
            title="Daily Percentage Change (%)",
        )
        fig_pct.update_layout(xaxis_title="% Change", yaxis_title="", height=360)
        st.plotly_chart(fig_pct)

    c3, c4 = st.columns(2, gap="large")
    with c3:
        vol_df = latest_df.sort_values("Trading_Volume", ascending=False).head(15)
        fig_vol = px.bar(
            vol_df,
            x="Symbol",
            y="Trading_Volume",
            color="Sector",
            hover_data=["Stock_Name", "Current_Price"],
            title="Trading Volume by Stock",
        )
        fig_vol.update_layout(xaxis_title="", yaxis_title="Volume (Shares)", height=360)
        st.plotly_chart(fig_vol)

    with c4:
        trend_symbols = st.multiselect(
            "Filter Price History Chart by Symbol",
            options=sorted(df["Symbol"].unique().tolist()),
            default=sorted(df["Symbol"].unique().tolist())[:5],
        )
        hist_df = df[df["Symbol"].isin(trend_symbols)].sort_values("Collection_DateTime")
        fig_hist = px.line(
            hist_df,
            x="Collection_DateTime",
            y="Current_Price",
            color="Symbol",
            markers=True,
            hover_data=["Stock_Name", "Percent_Change", "Trading_Volume"],
            title="Collected Price History Over Time",
        )
        fig_hist.update_layout(xaxis_title="Collection Date & Time", yaxis_title="Price (EGP)", height=320)
        st.plotly_chart(fig_hist)

    st.subheader("Power BI-Ready Collected Data (`egx_stocks.csv`)")
    f1, f2 = st.columns([2, 1])
    symbol_filter = f1.multiselect(
        "Filter Table by Symbol",
        options=sorted(df["Symbol"].unique().tolist()),
        default=[],
    )
    show_latest_only = f2.checkbox("Show latest snapshot per stock only", value=False)

    table_df = latest_df if show_latest_only else df.sort_values("Collection_DateTime", ascending=False)
    if symbol_filter:
        table_df = table_df[table_df["Symbol"].isin(symbol_filter)]

    display_cols = [c for c in table_df.columns if c != "Collection_DateTime_Parsed"]
    st.dataframe(table_df[display_cols], hide_index=True)


def main() -> None:
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    st.title("Egyptian Stock Exchange (EGX) AI Agent & Dashboard")
    st.caption(
        "Ask in English or Arabic for any EGX company name or symbol -> live data is fetched "
        "and automatically saved into a Power BI-ready CSV."
    )

    df = load_csv_data(DEFAULT_CSV_PATH)
    api_key = render_sidebar(df)
    render_agent_and_lookup(api_key)
    render_dashboard_analytics(df)


if __name__ == "__main__":
    main()
