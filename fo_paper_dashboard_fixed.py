import streamlit as st
import yfinance as yf
import pandas as pd
from datetime import date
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
st.caption("Research and paper simulation only | Read-only Groww data | No real orders")
st.warning("Live Groww data requires an active data subscription and credentials stored privately in Streamlit Secrets. Until configured, this app uses daily index history only. Signals are educational context, not trade recommendations.")

INDEXES = {"NIFTY 50": "^NSEI", "BANK NIFTY": "^NSEBANK"}

@st.cache_data(ttl=300)
def get_index_data():
    output, charts = [], {}
    for label, ticker in INDEXES.items():
        try:
            df = yf.Ticker(ticker).history(period="6mo", interval="1d", auto_adjust=True)
            if df.empty or len(df) < 50:
                output.append({"Index": label, "Status": "Insufficient data"})
                continue
            close = df["Close"].dropna()
            sma20, sma50 = close.rolling(20).mean(), close.rolling(50).mean()
            delta = close.diff()
            gain = delta.clip(lower=0).rolling(14).mean()
            loss = (-delta.clip(upper=0)).rolling(14).mean()
            rs = gain / loss.replace(0, float("nan"))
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

with st.spinner("Loading daily index history..."):
    snapshots, charts = get_index_data()

st.subheader("Index trend monitor")
if snapshots:
    st.dataframe(pd.DataFrame(snapshots), use_container_width=True, hide_index=True)
for name, chart in charts.items():
    with st.expander(f"{name} — daily chart", expanded=False):
        st.line_chart(chart)
st.caption("Daily history comes from Yahoo Finance and may be delayed or unavailable. It is not intraday execution data.")

st.divider()
st.subheader("Groww live option-chain viewer (read-only)")
st.write("This section only reads market data. It cannot place, modify or cancel orders.")
try:
    api_key = st.secrets.get("GROWW_API_KEY", "")
    api_secret = st.secrets.get("GROWW_API_SECRET", "")
except Exception:
    api_key, api_secret = "", ""

if not api_key or not api_secret:
    st.info("Groww credentials are not configured. Do not paste API keys into this page or GitHub. Add GROWW_API_KEY and GROWW_API_SECRET under Streamlit app Settings → Secrets only after your Groww API access is ready.")
else:
    underlying = st.selectbox("Underlying", ["NIFTY", "BANKNIFTY"], key="groww_underlying")
    if st.button("Connect to Groww and load expiries", type="primary"):
        try:
            with st.spinner("Authenticating with Groww..."):
                client = create_groww_client(api_key, api_secret)
                expiries = get_option_expiries(client, underlying)
                if isinstance(expiries, dict):
                    expiries = expiries.get("expiries", [])
                st.session_state["groww_expiries"] = expiries or []
                st.session_state["groww_underlying_loaded"] = underlying
            if not expiries:
                st.warning("Groww returned no expiry dates for this underlying.")
        except Exception as exc:
            st.error(f"Groww connection/data request failed: {type(exc).__name__}: {exc}")

    expiries = st.session_state.get("groww_expiries", [])
    if expiries and st.session_state.get("groww_underlying_loaded") == underlying:
        chosen_expiry = st.selectbox("Expiry date", expiries)
        if st.button("Fetch live option chain"):
            try:
                client = create_groww_client(api_key, api_secret)
                chain = get_option_chain(client, underlying, date.fromisoformat(str(chosen_expiry)))
                strikes = chain.get("strikes", {}) if isinstance(chain, dict) else {}
                rows = []
                for strike, sides in strikes.items():
                    ce, pe = sides.get("CE", {}), sides.get("PE", {})
                    ceg, peg = ce.get("greeks", {}) or {}, pe.get("greeks", {}) or {}
                    rows.append({
                        "Strike": float(strike),
                        "CE LTP": ce.get("ltp"), "CE OI": ce.get("open_interest"), "CE Volume": ce.get("volume"),
                        "CE Delta": ceg.get("delta"), "CE IV": ceg.get("iv"),
                        "PE LTP": pe.get("ltp"), "PE OI": pe.get("open_interest"), "PE Volume": pe.get("volume"),
                        "PE Delta": peg.get("delta"), "PE IV": peg.get("iv"),
                        "CE Symbol": ce.get("trading_symbol"), "PE Symbol": pe.get("trading_symbol")
                    })
                if rows:
                    st.metric("Underlying LTP (Groww)", f"₹{chain.get('underlying_ltp', 0):,.2f}")
                    st.dataframe(pd.DataFrame(rows).sort_values("Strike"), use_container_width=True, hide_index=True)
                    st.caption("Live snapshot returned by Groww when your plan permits it. Refresh manually for a new snapshot; this is not a streaming feed.")
                else:
                    st.warning("Groww returned an empty option chain.")
            except Exception as exc:
                st.error(f"Option-chain request failed: {type(exc).__name__}: {exc}")

st.divider()
st.subheader("CE / PE buying paper simulator")
st.write("Manual premium simulator only. Quantity is entered in units; confirm the actual contract lot size separately.")
with st.form("option_simulator"):
    c1, c2 = st.columns(2)
    with c1:
        sim_underlying = st.selectbox("Underlying", ["NIFTY", "BANK NIFTY"], key="sim_underlying")
        option_type = st.selectbox("Option type", ["CE", "PE"])
        strike = st.number_input("Strike price", min_value=0.0, value=0.0, step=50.0)
        expiry_ref = st.text_input("Expiry (reference)", placeholder="YYYY-MM-DD")
    with c2:
        entry_premium = st.number_input("Buy premium (₹)", min_value=0.0, value=100.0, step=1.0)
        exit_premium = st.number_input("Hypothetical sell premium (₹)", min_value=0.0, value=110.0, step=1.0)
        quantity = st.number_input("Total quantity (units)", min_value=1, value=25, step=1)
    submitted = st.form_submit_button("Calculate simulated P&L")

if submitted:
    pnl = (exit_premium - entry_premium) * quantity
    invested = entry_premium * quantity
    st.metric("Simulated gross P&L", f"₹{pnl:,.2f}", f"{(pnl / invested * 100):.2f}% return on premium" if invested else "—")
    st.write(f"Contract entered: **{sim_underlying} {strike:g} {option_type}** | Expiry reference: **{expiry_ref or 'not entered'}**")
    st.write(f"Premium paid: ₹{invested:,.2f} | Exit value: ₹{exit_premium * quantity:,.2f}")
    st.caption("Gross calculation only. Brokerage, STT, exchange charges, GST, stamp duty, slippage and taxes are excluded.")

st.divider()
st.subheader("Current limitations")
st.markdown("""
- Daily index chart is historical context, not live intraday data.
- Groww option-chain access works only after valid credentials and the required live-data subscription are active.
- The option chain is a manually refreshed snapshot, not a continuous alerting system.
- No automatic trade selection, order placement, stop-loss execution or real-money trading is enabled.
- Test the data and paper process before considering any live decision.
""")
