"""NIFTY & BANK NIFTY research dashboard.
Read-only Groww market data + historical context + rule-based watchlist +
risk planner + session-only paper-trade journal. Never places real orders.
"""
from __future__ import annotations
from datetime import date
from typing import Any
import pandas as pd
import streamlit as st
import yfinance as yf
from groww_readonly import create_groww_client, get_index_quote, get_option_chain, get_option_expiries

st.set_page_config(page_title="NIFTY F&O Trading Desk", page_icon="📈", layout="wide")
st.markdown("""
<style>
.stApp{background:#0b1220;color:#edf3fb}
[data-testid="stMetric"]{background:#152238;padding:14px;border-radius:12px;border:1px solid #2a3c58}
div[data-testid="stDataFrame"]{border:1px solid #2a3c58;border-radius:10px}
.desk-note{padding:13px 16px;border-radius:10px;background:#172a43;border:1px solid #29496e}
</style>
""", unsafe_allow_html=True)

INDEXES={"NIFTY":"^NSEI","BANKNIFTY":"^NSEBANK"}
LABELS={"NIFTY":"NIFTY 50","BANKNIFTY":"BANK NIFTY"}

@st.cache_data(ttl=300, show_spinner=False)
def load_history(symbol: str) -> pd.DataFrame:
    df=yf.Ticker(symbol).history(period="9mo",interval="1d",auto_adjust=True)
    return df.dropna(subset=["Close"]) if not df.empty else df

def indicators(df: pd.DataFrame) -> dict[str,Any]:
    close=df["Close"].astype(float)
    sma20=close.rolling(20).mean(); sma50=close.rolling(50).mean()
    delta=close.diff(); gain=delta.clip(lower=0).rolling(14).mean()
    loss=(-delta.clip(upper=0)).rolling(14).mean()
    rs=gain/loss.replace(0,float("nan")); rsi_line=100-100/(1+rs)
    last=float(close.iloc[-1]); fast=float(sma20.iloc[-1]); slow=float(sma50.iloc[-1])
    rsi=float(rsi_line.iloc[-1]) if pd.notna(rsi_line.iloc[-1]) else 50.0
    if last>fast>slow and rsi>=52: bias,score="Bullish trend",2
    elif last<fast<slow and rsi<=48: bias,score="Bearish trend",-2
    else: bias,score="Mixed / wait",0
    momentum="Overbought zone" if rsi>=70 else ("Oversold zone" if rsi<=30 else "Neutral momentum")
    return {"last":last,"sma20":fast,"sma50":slow,"rsi":rsi,"bias":bias,"score":score,
            "momentum":momentum,"date":str(close.index[-1].date()),
            "chart":pd.DataFrame({"Close":close,"SMA 20":sma20,"SMA 50":sma50})}

def secrets():
    try: return str(st.secrets.get("GROWW_API_KEY","")).strip(),str(st.secrets.get("GROWW_API_SECRET","")).strip()
    except Exception: return "",""

def num(v, default=0.0):
    try: return default if v is None or pd.isna(v) else float(v)
    except (TypeError,ValueError): return default

def chain_frame(chain: dict) -> pd.DataFrame:
    rows=[]
    for strike,sides in (chain.get("strikes",{}) or {}).items():
        sides=sides or {}; ce=sides.get("CE",{}) or {}; pe=sides.get("PE",{}) or {}
        ceg=ce.get("greeks",{}) or {}; peg=pe.get("greeks",{}) or {}
        try: strike=float(strike)
        except (TypeError,ValueError): continue
        rows.append({"Strike":strike,"CE LTP":ce.get("ltp"),"CE OI":ce.get("open_interest"),
          "CE Volume":ce.get("volume"),"CE IV":ceg.get("iv"),"CE Delta":ceg.get("delta"),
          "CE Symbol":ce.get("trading_symbol"),"PE LTP":pe.get("ltp"),"PE OI":pe.get("open_interest"),
          "PE Volume":pe.get("volume"),"PE IV":peg.get("iv"),"PE Delta":peg.get("delta"),
          "PE Symbol":pe.get("trading_symbol")})
    return pd.DataFrame(rows).sort_values("Strike") if rows else pd.DataFrame()

st.title("📈 NIFTY & BANK NIFTY — Trading Desk")
st.caption("Market research • option-chain analysis • risk planner • paper trading • no real orders")

with st.sidebar:
    st.header("Desk controls")
    underlying=st.selectbox("Primary index",["NIFTY","BANKNIFTY"],format_func=lambda x:LABELS[x])
    refresh=st.button("↻ Refresh market data",use_container_width=True)
    st.caption("Historical cache: 5 minutes. Groww option chain: manual snapshot.")
    st.divider(); st.subheader("Risk planner")
    capital=st.number_input("Paper account capital (₹)",min_value=1000,value=50000,step=5000)
    risk_pct=st.slider("Maximum planned risk per trade (%)",0.25,2.0,0.5,0.25)
    risk_limit=capital*risk_pct/100
    st.metric("Planned risk limit",f"₹{risk_limit:,.0f}")
    st.caption("Planning limit only; not an order or guarantee.")

if refresh:
    st.cache_data.clear()
    for k in ["groww_chain","groww_chain_underlying","groww_chain_expiry","groww_authenticated"]:
        st.session_state.pop(k,None)

api_key,api_secret=secrets(); ready=bool(api_key and api_secret)
if not ready:
    st.markdown('<div class="desk-note">Groww live data is not connected. Historical context and paper tools remain available. Never paste API credentials into this page or GitHub.</div>',unsafe_allow_html=True)

st.header("1. Market overview")
states={}
c1,c2=st.columns(2)
for col,symbol in [(c1,"NIFTY"),(c2,"BANKNIFTY")]:
    with col:
        st.subheader(LABELS[symbol])
        try:
            hist=load_history(INDEXES[symbol])
            if hist.empty or len(hist)<50:
                states[symbol]=None; st.warning("Not enough daily history returned.")
            else:
                s=indicators(hist); states[symbol]=s
                a,b,c=st.columns(3)
                a.metric("Last daily close",f"{s['last']:,.2f}")
                b.metric("RSI 14",f"{s['rsi']:.1f}")
                c.metric("Trend",s["bias"])
                st.caption(f"Data date: {s['date']} • {s['momentum']} • historical context")
                with st.expander("View daily chart"): st.line_chart(s["chart"])
        except Exception as e:
            states[symbol]=None; st.error(f"Historical data unavailable: {type(e).__name__}")
st.warning("Yahoo Finance daily candles are not live intraday prices. Do not use them to time an intraday options entry.")

st.divider(); st.header("2. Groww live quote and option chain")
chain=pd.DataFrame(); live_spot=None
if not ready:
    st.info("Groww data requires an active API subscription and credentials in Streamlit Settings → Secrets.")
else:
    if st.button("Authenticate with Groww",type="primary"):
        try:
            create_groww_client(api_key,api_secret)
            st.session_state["groww_authenticated"]=True
            st.success("Groww authentication succeeded for this session.")
        except Exception as e:
            st.session_state["groww_authenticated"]=False
            st.error(f"Authentication failed: {type(e).__name__}: {e}")
    if st.session_state.get("groww_authenticated"):
        try:
            client=create_groww_client(api_key,api_secret)
            quote=get_index_quote(client,underlying)
            live_spot=num(quote.get("ltp"),None)
            if live_spot is not None: st.metric(f"{LABELS[underlying]} live quote",f"₹{live_spot:,.2f}")
        except Exception as e: st.error(f"Live quote unavailable: {type(e).__name__}: {e}")
        try: expiries=get_option_expiries(client,underlying)
        except Exception as e:
            expiries=[]; st.error(f"Could not load expiries: {type(e).__name__}: {e}")
        if expiries:
            x,y=st.columns([2,1])
            with x: expiry=st.selectbox("Expiry",expiries,key=f"expiry_{underlying}")
            with y:
                st.write("")
                load=st.button("Load option chain",type="primary",use_container_width=True)
            if load:
                try:
                    with st.spinner("Fetching option-chain snapshot..."):
                        raw=get_option_chain(client,underlying,expiry)
                    st.session_state["groww_chain"]=raw
                    st.session_state["groww_chain_underlying"]=underlying
                    st.session_state["groww_chain_expiry"]=expiry
                    st.success("Option-chain snapshot loaded.")
                except Exception as e: st.error(f"Option-chain request failed: {type(e).__name__}: {e}")
        else: st.warning("No expiries returned. Check API access and symbol support.")
        raw=st.session_state.get("groww_chain")
        if raw and st.session_state.get("groww_chain_underlying")==underlying:
            chain=chain_frame(raw); expiry=st.session_state.get("groww_chain_expiry")
            if not chain.empty:
                spot=num(raw.get("underlying_ltp"),live_spot)
                st.metric("Option-chain underlying LTP",f"₹{spot:,.2f}")
                if spot:
                    atm_i=(chain["Strike"]-spot).abs().idxmin(); atm=float(chain.loc[atm_i,"Strike"])
                    max_w=max(2,min(15,len(chain)//2))
                    wing=st.slider("Strikes either side of ATM",2,max_w,min(5,max_w))
                    shown=chain[chain["Strike"].between(atm-wing*100,atm+wing*100)]
                else: shown=chain
                st.dataframe(shown,use_container_width=True,hide_index=True,height=420)
                st.caption(f"Expiry {expiry}. Manual snapshot, not streaming. OI is snapshot OI, not change-in-OI.")
            else: st.warning("Groww returned an empty option chain.")

st.divider(); st.header("3. Setup watchlist — rule-based filter, not a trade call")
s=states.get(underlying)
if s and not chain.empty:
    spot=num(st.session_state.get("groww_chain",{}).get("underlying_ltp"),s["last"])
    atm_i=(chain["Strike"]-spot).abs().idxmin(); atm=chain.loc[atm_i]
    ce_oi=num(atm.get("CE OI")); pe_oi=num(atm.get("PE OI"))
    pcr=pe_oi/ce_oi if ce_oi else None
    if s["score"]>0: setup,option,premium="CE watch",atm.get("CE Symbol"),atm.get("CE LTP")
    elif s["score"]<0: setup,option,premium="PE watch",atm.get("PE Symbol"),atm.get("PE LTP")
    else: setup,option,premium="No directional setup","—",None
    st.dataframe(pd.DataFrame([{"Watch setup":setup,"Daily trend":s["bias"],"ATM contract":option or "—",
       "Premium snapshot":premium,"ATM CE volume":atm.get("CE Volume"),"ATM PE volume":atm.get("PE Volume"),
       "ATM OI PCR (PE/CE)":pcr}]),use_container_width=True,hide_index=True)
    st.caption("This combines daily trend with one option-chain snapshot only. It does not assess bid/ask spread, intraday momentum, news or strategy validity. Not an entry signal.")
else:
    st.info("Load a Groww option-chain snapshot to populate this filter. No credentials? This section stays inactive by design.")

st.divider(); st.header("4. Entry, stop-loss and target planner")
st.write("Hypothetical premium planning only. Quantity is based on your selected lot size; confirm the current exchange lot size separately.")
with st.form("risk_plan"):
    a,b,c=st.columns(3)
    with a:
        entry=st.number_input("Buy premium (₹)",min_value=0.05,value=100.0,step=1.0)
        stop_pct=st.number_input("Stop-loss distance (%)",min_value=1.0,max_value=80.0,value=25.0)
    with b:
        target_pct=st.number_input("Target distance (%)",min_value=1.0,max_value=300.0,value=50.0)
        lot_size=st.number_input("Units per lot (confirm)",min_value=1,value=25,step=1)
    with c:
        lots=st.number_input("Lots to simulate",min_value=1,value=1,step=1)
        calc=st.form_submit_button("Calculate plan",type="primary")
if calc:
    sl=entry*(1-stop_pct/100); target=entry*(1+target_pct/100)
    units=int(lot_size*lots); total_risk=(entry-sl)*units
    outlay=entry*units; rr=(target-entry)/(entry-sl) if entry>sl else 0
    a,b,c,d=st.columns(4)
    a.metric("Stop-loss premium",f"₹{sl:.2f}")
    b.metric("Target premium",f"₹{target:.2f}")
    c.metric("Premium outlay",f"₹{outlay:,.2f}")
    d.metric("Planned max loss",f"₹{total_risk:,.2f}")
    st.write(f"Risk : reward = **1 : {rr:.2f}**")
    if total_risk>risk_limit: st.error(f"Risk ₹{total_risk:,.0f} exceeds your planned limit ₹{risk_limit:,.0f}. Reduce quantity.")
    else: st.success("Within your planned risk limit before costs and slippage.")
    st.caption("Gaps and slippage can make actual loss larger. Fees, taxes and charges excluded.")

st.divider(); st.header("5. Paper-trade journal")
st.caption("Trades are held in this browser session only. Download CSV to keep a permanent copy.")
if "paper_trades" not in st.session_state: st.session_state["paper_trades"]=[]
with st.form("trade_journal"):
    a,b,c=st.columns(3)
    with a:
        trade_date=st.date_input("Date",value=date.today())
        trade_under=st.selectbox("Underlying",["NIFTY","BANKNIFTY"],key="journal_under")
        side=st.selectbox("Option type",["CE","PE"])
    with b:
        strike=st.number_input("Strike price",min_value=0.0,value=0.0,step=50.0)
        expiry_note=st.text_input("Expiry",placeholder="YYYY-MM-DD")
        qty=st.number_input("Quantity (units)",min_value=1,value=25,step=1)
    with c:
        buy=st.number_input("Entry premium (₹)",min_value=0.0,value=100.0)
        sell=st.number_input("Exit premium (₹)",min_value=0.0,value=0.0)
        status=st.selectbox("Trade status",["Open","Closed"])
    note=st.text_input("Setup / notes")
    add=st.form_submit_button("Add paper trade")
if add:
    if status=="Closed" and sell<=0: st.error("Enter an exit premium for a closed trade.")
    else:
        pnl=(sell-buy)*qty if status=="Closed" else None
        st.session_state["paper_trades"].append({"Date":str(trade_date),"Underlying":trade_under,
          "Option":side,"Strike":strike,"Expiry":expiry_note,"Quantity":int(qty),
          "Entry premium":buy,"Exit premium":sell if status=="Closed" else None,
          "Status":status,"Gross P&L":pnl,"Notes":note})
        st.success("Paper trade added.")
trades=pd.DataFrame(st.session_state["paper_trades"])
if not trades.empty:
    closed=trades[trades["Status"]=="Closed"]
    pnl_series=pd.to_numeric(closed["Gross P&L"],errors="coerce").fillna(0)
    a,b,c=st.columns(3)
    a.metric("Trades logged",len(trades))
    b.metric("Closed gross P&L",f"₹{pnl_series.sum():,.2f}")
    c.metric("Closed win rate",f"{(pnl_series.gt(0).mean()*100):.1f}%" if len(closed) else "—")
    st.dataframe(trades,use_container_width=True,hide_index=True)
    st.download_button("Download journal CSV",trades.to_csv(index=False).encode("utf-8"),
      file_name="paper_trade_journal.csv",mime="text/csv")
    if st.button("Clear session journal"):
        st.session_state["paper_trades"]=[]; st.rerun()
else: st.info("No paper trades logged yet. Add a simulated trade above.")

st.divider(); st.header("Data status and limits")
st.markdown("""
- Historical trend: Yahoo Finance daily candles; may be delayed or unavailable.
- Live quote and option chain: Groww API after subscription and private credentials.
- Option chain is manually refreshed, not a streaming feed; OI is a snapshot.
- The watchlist is a simple research filter, not a proven strategy or trade recommendation.
- No automatic news feed, push alerts, real orders or stop-loss execution.
- Journal is session-only; download its CSV before closing the app.
""")
st.caption("Educational research tool only. Options can lose the full premium. Paper results do not predict live performance.")
