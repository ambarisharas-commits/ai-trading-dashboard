import streamlit as st
import yfinance as yf
import pandas as pd
from groww_readonly import create_groww_client, get_option_expiries, get_option_chain
st.set_page_config(page_title="NIFTY F&O Paper Lab", page_icon="📊", layout="wide")

st.markdown("""
<style>
.stApp {background:#101722;color:#edf3fb}
[data-testid="stMetric"] {background:#1b293a;padding:14px;border-radius:12px;border:1px solid #304155}
h1,h2,h3 {color:#edf3fb}
</style>
""", unsafe_allow_html=True)

st.title("📊 NIFTY & BANK NIFTY — F&O PAPER LAB")
st.caption("Educational research and simulation only | No broker connection | No real orders")
st.warning("This version uses daily index data, not a live option chain. CE/PE premiums must be entered manually for the simulator. Do not treat trend bias as a trade recommendation.")

INDEXES = {"NIFTY 50": "^NSEI", "BANK NIFTY": "^NSEBANK"}

@st.cache_data(ttl=300)
def get_index_data():
    output = []
    charts = {}
    for label, ticker in INDEXES.items():
        try:
            df = yf.Ticker(ticker).history(period="6mo", interval="1d", auto_adjust=True)
            if df.empty or len(df) < 50:
                output.append({"Index": label, "Status": "Insufficient data"})
                continue
            close = df["Close"].dropna()
            sma20 = close.rolling(20).mean()
            sma50 = close.rolling(50).mean()
            delta = close.diff()
            avg_gain = delta.clip(lower=0).rolling(14).mean()
            avg_loss = (-delta.clip(upper=0)).rolling(14).mean()
            rs = avg_gain / avg_loss.replace(0, float("nan"))
            rsi_line = 100 - 100 / (1 + rs)
            rsi = float(rsi_line.iloc[-1]) if pd.notna(rsi_line.iloc[-1]) else 50.0
            last, fast, slow = float(close.iloc[-1]), float(sma20.iloc[-1]), float(sma50.iloc[-1])
            if last > fast > slow and rsi >= 50:
                bias = "BULLISH TREND CONTEXT"
            elif last < fast < slow and rsi <= 50:
                bias = "BEARISH TREND CONTEXT"
            else:
                bias = "MIXED — NO CLEAR BIAS"
            output.append({"Index": label, "Latest daily close": round(last, 2), "SMA 20": round(fast, 2), "SMA 50": round(slow, 2), "RSI 14": round(rsi, 1), "Trend context": bias, "Data date": str(close.index[-1].date())})
            charts[label] = pd.DataFrame({"Close": close, "SMA 20": sma20, "SMA 50": sma50})
        except Exception as exc:
            output.append({"Index": label, "Status": f"Data unavailable ({type(exc).__name__})"})
    return output, charts

with st.spinner("Loading daily index data..."):
    snapshots, charts = get_index_data()

st.subheader("Index trend monitor")
if snapshots:
    st.dataframe(pd.DataFrame(snapshots), use_container_width=True, hide_index=True)
for index_name, chart in charts.items():
    with st.expander(f"{index_name} — daily chart", expanded=False):
        st.line_chart(chart)
st.caption("Source: Yahoo Finance historical daily data. It may be delayed, incomplete, or unavailable. It is not suitable for intraday execution.")

st.divider()
st.subheader("CE / PE buying paper simulator")
st.write("Enter the option premium you observed in your broker app. This calculator simulates a long option position only; it does not fetch or verify the contract, expiry, strike, lot size, or premium.")

with st.form("option_simulator"):
    c1, c2 = st.columns(2)
    with c1:
        underlying = st.selectbox("Underlying", ["NIFTY", "BANK NIFTY"])
        option_type = st.selectbox("Option type", ["CE", "PE"])
        strike = st.number_input("Strike price", min_value=0.0, value=0.0, step=50.0)
        expiry = st.text_input("Expiry (for your reference)", placeholder="DD-MMM-YYYY")
    with c2:
        entry_premium = st.number_input("Buy premium (₹)", min_value=0.0, value=100.0, step=1.0)
        exit_premium = st.number_input("Hypothetical sell premium (₹)", min_value=0.0, value=110.0, step=1.0)
        quantity = st.number_input("Total quantity (units, not lots)", min_value=1, value=25, step=1)
    submitted = st.form_submit_button("Calculate simulated P&L")

if submitted:
    pnl = (exit_premium - entry_premium) * quantity
    invested = entry_premium * quantity
    st.metric("Simulated gross P&L", f"₹{pnl:,.2f}", f"{(pnl / invested * 100):.2f}% return on premium" if invested else "—")
    st.write(f"Contract entered: **{underlying} {strike:g} {option_type}** | Expiry reference: **{expiry or 'not entered'}**")
    st.write(f"Premium paid: ₹{invested:,.2f} | Exit value: ₹{exit_premium * quantity:,.2f}")
    st.caption("Gross calculation only. Brokerage, STT, exchange charges, GST, stamp duty, slippage and taxes are excluded. Verify the actual exchange lot size and contract details before any real-world decision.")

st.divider()
st.subheader("What this version can and cannot do")
st.markdown("""
**Available now**
- Display NIFTY 50 and BANK NIFTY daily trend context.
- Show SMA 20, SMA 50 and RSI 14.
- Calculate hypothetical P&L for buying a CE or PE using premiums you enter.

**Not connected yet**
- Live NSE option chain, live CE/PE premiums, Greeks or implied volatility.
- Automated contract selection, entries, exits or continuous monitoring.
- Groww API or real order placement.

The next engineering step is to connect an approved real-time market-data feed and validate its option-chain fields. Only after that can we test automated paper entries/exits. Keep this in simulation mode.
""")
