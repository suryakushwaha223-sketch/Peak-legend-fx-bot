import streamlit as st
import yfinance as yf
import pandas as pd
import requests
from datetime import datetime, timezone

st.set_page_config(page_title="Peak Legend FX Bot", layout="wide")
st.title("📈 Peak Legend FX — AI SMC, Risk & News Engine")

# --- SIDEBAR: RISK & ACCOUNT SETTINGS ---
st.sidebar.header("⚙️ Risk Management & Settings")
pair_map = {
    "EUR/USD": "EURUSD=X",
    "GBP/USD": "GBPUSD=X",
    "USD/JPY": "USDJPY=X",
    "XAU/USD (Gold)": "GC=F"
}
selected_pair = st.sidebar.selectbox("Currency Pair Chunein", list(pair_map.keys()))
balance = st.sidebar.number_input("Account Balance ($)", min_value=10.0, value=1000.0, step=50.0)
risk_pct = st.sidebar.slider("Risk Per Trade (%)", min_value=0.5, max_value=3.0, value=1.0, step=0.5)
rr_ratio = st.sidebar.selectbox("Risk-to-Reward (R:R)", [2.0, 3.0, 4.0, 5.0], index=1)
max_daily_dd = st.sidebar.slider("Daily Drawdown Kill-Switch (%)", min_value=1.0, max_value=5.0, value=3.0, step=0.5)

# --- 1. KILLZONE SESSION CHECKER (UTC) ---
def check_killzone():
    now_utc = datetime.now(timezone.utc)
    hour = now_utc.hour
    if 7 <= hour <= 10:
        return "🟢 London Killzone Active (High Institutional Volume)"
    elif 12 <= hour <= 16:
        return "🟢 New York Killzone Active (Peak Liquidity)"
    elif 0 <= hour <= 4:
        return "🟡 Asian Session (Range / Liquidity Building)"
    else:
        return "🔴 Off-Session (Low Volume — Avoid Fakeouts)"

# --- 2. LIVE ECONOMIC NEWS CHECKER ---
def get_forex_news():
    url = "https://faireconomy.media"
    try:
        res = requests.get(url, timeout=6)
        if res.status_code == 200:
            data = res.json()
            high_impact = [
                e for e in data 
                if e.get("impact") == "High" and e.get("country") in ["USD", "EUR", "GBP", "JPY"]
            ]
            return high_impact[:8]
    except Exception:
        pass
    return []

# --- 3. SMC & MARKET STRUCTURE ANALYSIS ---
def analyze_market(ticker):
    df = yf.download(ticker, period="5d", interval="15m", progress=False)
    if df.empty or len(df) < 50:
        return None
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df["EMA_20"] = df["Close"].ewm(span=20).mean()
    df["EMA_50"] = df["Close"].ewm(span=50).mean()

    last_close = float(df["Close"].iloc[-1])
    swing_high = float(df["High"].iloc[-20:-1].max())
    swing_low = float(df["Low"].iloc[-20:-1].min())
    ema20 = float(df["EMA_20"].iloc[-1])
    ema50 = float(df["EMA_50"].iloc[-1])

    # Fair Value Gap (FVG) Detection on last 3 completed candles
    c1_high = float(df["High"].iloc[-4])
    c1_low = float(df["Low"].iloc[-4])
    c3_low = float(df["Low"].iloc[-2])
    c3_high = float(df["High"].iloc[-2])

    bullish_fvg = c3_low > c1_high
    bearish_fvg = c3_high < c1_low

    # Premium / Discount Zone (50% Equilibrium)
    equilibrium = (swing_high + swing_low) / 2.0
    zone = "Discount Zone (Cheap - Good for Buy)" if last_close < equilibrium else "Premium Zone (Expensive - Good for Sell)"

    if last_close > ema20 and ema20 > ema50:
        signal = "BUY"
        fvg_tag = " + Bullish FVG Confirmed" if bullish_fvg else ""
        reason = f"Bullish BOS Structure{fvg_tag} | {zone}"
        sl = round(swing_low, 5)
        risk_dist = abs(last_close - sl)
        if risk_dist == 0:
            risk_dist = last_close * 0.0015
            sl = round(last_close - risk_dist, 5)
        tp = round(last_close + (risk_dist * rr_ratio), 5)
    elif last_close < ema20 and ema20 < ema50:
        signal = "SELL"
        fvg_tag = " + Bearish FVG Confirmed" if bearish_fvg else ""
        reason = f"Bearish BOS Structure{fvg_tag} | {zone}"
        sl = round(swing_high, 5)
        risk_dist = abs(sl - last_close)
        if risk_dist == 0:
            risk_dist = last_close * 0.0015
            sl = round(last_close + risk_dist, 5)
        tp = round(last_close - (risk_dist * rr_ratio), 5)
    else:
        signal = "WAIT (NO TRADE)"
        reason = f"Consolidation / Liquidity Sweep Risk | {zone}"
        sl, tp, risk_dist = 0.0, 0.0, 0.0

    return {
        "df": df,
        "price": round(last_close, 5),
        "signal": signal,
        "reason": reason,
        "sl": sl,
        "tp": tp,
        "risk_dist": risk_dist,
        "equilibrium": round(equilibrium, 5)
    }

# --- MAIN UI LAYOUT ---
st.info(f"🕒 **Current Session Status:** {check_killzone()} | 🛡️ **Daily Loss Limit:** ${balance * (max_daily_dd/100):.2f} ({max_daily_dd}%)")

news_list = get_forex_news()
analysis = analyze_market(pair_map[selected_pair])

st.subheader("📰 Live High-Impact Economic News (This Week)")
if news_list:
    news_df = pd.DataFrame(news_list)[["date", "country", "title", "forecast", "previous"]]
    st.warning("⚠️ High-Impact News ke 30 minute pehle aur baad tak naye trades pause rakhein!")
    st.dataframe(news_df, use_container_width=True, hide_index=True)
else:
    st.success("Abhi koi immediate high-impact news feed block nahi kar rahi.")

st.divider()

if analysis:
    risk_amount = balance * (risk_pct / 100.0)
    pip_multiplier = 100 if "JPY" in selected_pair else (10 if "XAU" in selected_pair else 10000)
    sl_pips = round(analysis["risk_dist"] * pip_multiplier, 1)

    lot_size = round(risk_amount / (sl_pips * 10), 2) if sl_pips > 0 else 0.0
    lot_size = max(lot_size, 0.01) if sl_pips > 0 else 0.0

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Action Signal", analysis["signal"])
    col2.metric("Live Price", analysis["price"])
    col3.metric("Recommended Lot Size", f"{lot_size} Lots")
    col4.metric("Max Risk ($)", f"${risk_amount:.2f} ({risk_pct}%)")

    c1, c2, c3 = st.columns(3)
    c1.error(f"🛑 Stop-Loss (SL): {analysis['sl']} ({sl_pips} pips)")
    c2.success(f"🎯 Take-Profit (TP): {analysis['tp']} (1:{rr_ratio} R:R)")
    c3.info(f"🧠 SMC Analysis: {analysis['reason']}")

    st.subheader(f"📊 {selected_pair} Live Price Action & Equilibrium (15m)")
    chart_df = analysis["df"][["Close", "EMA_20", "EMA_50"]].tail(60).copy()
    chart_df["Equilibrium_50%"] = analysis["equilibrium"]
    st.line_chart(chart_df)
else:
    st.error("Market data load nahi ho paya. Thodi der baad refresh karein.")
    
