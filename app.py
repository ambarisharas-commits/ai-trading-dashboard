
import streamlit as st
import yfinance as yf
import pandas as pd
from datetime import datetime

# ==========================================
# AI TRADING TERMINAL - VERSION 1
# SIMULATION ONLY
# ==========================================

st.set_page_config(
    page_title="AI Trading Terminal",
    page_icon="📈",
    layout="wide"
)

# ---------- DESIGN ----------

st.markdown("""
<style>
.stApp {
    background-color: #101722;
    color: #edf3fb;
}
[data-testid="stMetric"] {
    background: #1b293a;
    padding: 15px;
    border-radius: 12px;
    border: 1px solid #304155;
}
h1, h2, h3 {
    color: #edf3fb;
}
.stButton button {
    background: #16a879;
    color: white;
    border-radius: 9px;
    width: 100%;
    font-weight: bold;
}
</style>
""", unsafe_allow_html=True)

# ---------- SETTINGS ----------

STARTING_CAPITAL = 50000
RISK_PER_TRADE = 250
MAX_POSITION_VALUE = 12500
MAX_POSITIONS = 2
STOP_PERCENT = 0.02

STOCKS = {
    "RELIANCE": "RELIANCE.NS",
    "TCS": "TCS.NS",
    "INFOSYS": "INFY.NS",
    "HDFC BANK": "HDFCBANK.NS",
    "ICICI BANK": "ICICIBANK.NS",
    "SBIN": "SBIN.NS",
    "ITC": "ITC.NS",
    "L&T": "LT.NS",
    "AXIS BANK": "AXISBANK.NS",
    "BHARTI AIRTEL": "BHARTIARTL.NS"
}

# ---------- ACCOUNT INITIALIZATION ----------

if "cash" not in st.session_state:
    st.session_state.cash = float(STARTING_CAPITAL)

if "positions" not in st.session_state:
    st.session_state.positions = {}

if "trades" not in st.session_state:
    st.session_state.trades = []

if "last_cycle" not in st.session_state:
    st.session_state.last_cycle = "Not started"

# ---------- MARKET DATA ----------

@st.cache_data(ttl=300)
def scan_market():

    results = []

    for name, symbol in STOCKS.items():

        try:
            data = yf.Ticker(symbol).history(
                period="6mo",
                interval="1d",
                auto_adjust=True
            )

            if len(data) < 50:
                continue

            close = data["Close"]
            volume = data["Volume"]

            sma20 = close.rolling(20).mean()
            sma50 = close.rolling(50).mean()

            change = close.diff()
            gain = change.clip(lower=0)
            loss = -change.clip(upper=0)

            avg_gain = gain.rolling(14).mean()
            avg_loss = loss.rolling(14).mean()

            rs = avg_gain / avg_loss.replace(0, float("nan"))
            rsi_series = 100 - (100 / (1 + rs))

            rsi = rsi_series.iloc[-1]

            if pd.isna(rsi):
                rsi = 100 if avg_gain.iloc[-1] > 0 else 50

            price = float(close.iloc[-1])
            volume_avg = volume.rolling(20).mean().iloc[-1]

            if pd.isna(volume_avg) or volume_avg <= 0:
                continue

            volume_ratio = float(volume.iloc[-1] / volume_avg)

            fast = float(sma20.iloc[-1])
            slow = float(sma50.iloc[-1])

            if (
                price > fast
                and fast > slow
                and 50 < rsi < 70
                and volume_ratio > 1.2
            ):
                signal = "BUY"

            elif price < fast and rsi < 45:
                signal = "SELL"

            else:
                signal = "HOLD"

            results.append({
                "Stock": name,
                "Price": price,
                "RSI": float(rsi),
                "Volume Ratio": volume_ratio,
                "Signal": signal,
                "Date": str(data.index[-1].date())
            })

        except Exception as error:
            print("Data error:", name, str(error))

    return results


# ---------- HEADER ----------

st.title("📈 AI TRADING TERMINAL")

st.caption(
    "INDIAN STOCK MARKET | AUTOMATED PAPER TRADING | V1"
)

st.success("SIMULATION MODE ACTIVE — REAL ORDERS DISABLED")

# ---------- SCANNER ----------

with st.spinner("Scanning NSE stocks..."):
    market_results = scan_market()

market = {
    item["Stock"]: item
    for item in market_results
}

# ---------- PORTFOLIO CALCULATIONS ----------

cash = st.session_state.cash
positions = st.session_state.positions

market_value = 0
unrealised_pnl = 0

for name, position in positions.items():

    price = market.get(name, {}).get(
        "Price", position["entry"]
    )

    value = position["qty"] * price
    pnl = position["qty"] * (
        price - position["entry"]
    )

    market_value += value
    unrealised_pnl += pnl

total_value = cash + market_value
total_pnl = total_value - STARTING_CAPITAL

# ---------- TOP METRICS ----------

c1, c2 = st.columns(2)

c1.metric(
    "Portfolio Value",
    f"₹{total_value:,.2f}",
    f"{total_pnl:,.2f} P/L"
)

c2.metric(
    "Available Cash",
    f"₹{cash:,.2f}"
)

c3, c4 = st.columns(2)

c3.metric(
    "Open Positions",
    len(positions)
)

c4.metric(
    "Unrealised P/L",
    f"₹{unrealised_pnl:,.2f}"
)

st.divider()

# ---------- AUTOMATED PAPER TRADING ----------

st.subheader("🤖 Paper Trading Engine")

st.write(
    "The engine evaluates signals and simulates entries "
    "and exits using the latest available daily prices."
)

if st.button("▶ RUN AUTOMATIC PAPER-TRADING CYCLE"):

    exit_count = 0
    buy_count = 0

    # EXIT EXISTING POSITIONS

    for name in list(positions.keys()):

        if name not in market:
            continue

        position = positions[name]
        price = market[name]["Price"]
        signal = market[name]["Signal"]

        if (
            price <= position["stop"]
            or signal == "SELL"
        ):

            qty = position["qty"]
            entry = position["entry"]

            proceeds = qty * price
            pnl = qty * (price - entry)

            st.session_state.cash += proceeds

            st.session_state.trades.append({
                "Date": datetime.now().strftime(
                    "%Y-%m-%d %H:%M"
                ),
                "Stock": name,
                "Action": "SELL",
                "Quantity": qty,
                "Price": price,
                "P/L": round(pnl, 2)
            })

            del st.session_state.positions[name]
            exit_count += 1

    # ENTER NEW POSITIONS

    for item in market_results:

        name = item["Stock"]
        price = item["Price"]

        if item["Signal"] != "BUY":
            continue

        if name in st.session_state.positions:
            continue

        if len(st.session_state.positions) >= MAX_POSITIONS:
            break

        stop = price * (1 - STOP_PERCENT)

        risk_per_share = price - stop

        qty_by_risk = int(
            RISK_PER_TRADE / risk_per_share
        )

        qty_by_capital = int(
            min(
                MAX_POSITION_VALUE,
                st.session_state.cash
            ) / price
        )

        qty = min(qty_by_risk, qty_by_capital)

        if qty <= 0:
            continue

        cost = qty * price

        st.session_state.cash -= cost

        st.session_state.positions[name] = {
            "entry": price,
            "qty": qty,
            "stop": stop
        }

        st.session_state.trades.append({
            "Date": datetime.now().strftime(
                "%Y-%m-%d %H:%M"
            ),
            "Stock": name,
            "Action": "BUY",
            "Quantity": qty,
            "Price": price,
            "P/L": 0.0
        })

        buy_count += 1

    st.session_state.last_cycle = (
        datetime.now().strftime("%Y-%m-%d %H:%M")
    )

    st.success(
        f"Cycle completed. Virtual buys: {buy_count} | "
        f"Virtual exits: {exit_count}"
    )

    st.rerun()

st.caption(
    f"Last simulation cycle: {st.session_state.last_cycle}"
)

st.divider()

# ---------- DASHBOARD TABS ----------

tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Market Scanner",
    "💼 Portfolio",
    "📜 Trade History",
    "🛡 Risk Monitor"
])

# ---------- MARKET SCANNER ----------

with tab1:

    st.subheader("NSE Stock Scanner")

    if market_results:

        df = pd.DataFrame(market_results)

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True
        )

        buy_count = sum(
            1 for x in market_results
            if x["Signal"] == "BUY"
        )

        st.info(
            f"Stocks scanned: {len(df)} | "
            f"BUY signals: {buy_count}"
        )

    else:
        st.warning(
            "No market data available. Try refreshing later."
        )

# ---------- PORTFOLIO ----------

with tab2:

    st.subheader("Open Positions")

    portfolio = []

    for name, position in positions.items():

        price = market.get(name, {}).get(
            "Price", position["entry"]
        )

        qty = position["qty"]
        entry = position["entry"]

        pnl = qty * (price - entry)

        portfolio.append({
            "Stock": name,
            "Quantity": qty,
            "Entry": round(entry, 2),
            "Current Price": round(price, 2),
            "Stop Loss": round(position["stop"], 2),
            "Profit/Loss": round(pnl, 2)
        })

    if portfolio:

        st.dataframe(
            pd.DataFrame(portfolio),
            use_container_width=True,
            hide_index=True
        )

    else:
        st.info("No open virtual positions.")

    st.subheader("Portfolio Performance")

    st.metric(
        "Total Account Value",
        f"₹{total_value:,.2f}",
        f"₹{total_pnl:,.2f}"
    )

# ---------- TRADE HISTORY ----------

with tab3:

    st.subheader("Completed and Recorded Trades")

    if st.session_state.trades:

        history = pd.DataFrame(
            st.session_state.trades
        )

        st.dataframe(
            history,
            use_container_width=True,
            hide_index=True
        )

        csv = history.to_csv(index=False)

        st.download_button(
            "Download Trade History",
            data=csv,
            file_name="paper_trading_history.csv",
            mime="text/csv"
        )

    else:
        st.info("No simulated trades recorded yet.")

# ---------- RISK MONITOR ----------

with tab4:

    st.subheader("Risk Management")

    st.metric("Starting Capital", "₹50,000")
    st.metric("Maximum Risk Per Trade", "₹250")
    st.metric("Maximum Position Value", "₹12,500")
    st.metric("Maximum Open Positions", "2")
    st.metric("Stop Loss", "2%")

    st.warning(
        "These are configured simulation limits. "
        "The system is not yet a validated risk-management "
        "or live trading platform."
    )

# ---------- FOOTER ----------

st.divider()

st.caption(
    "AI Trading Terminal V1 | Educational paper trading only. "
    "Uses Yahoo Finance historical daily data. "
    "Prices may be delayed or incomplete. "
    "Brokerage, taxes and slippage are not included. "
    "No real orders are placed."
)
