#!/usr/bin/env python3
"""
1-year trend analyzer for NSE (India) stocks AND indices.

Pulls 1y of daily OHLCV from Yahoo Finance, computes classic technical
indicators, and emits a BUY / ACCUMULATE / HOLD / AVOID label based on
a transparent rule-based score.

This is NOT financial advice. It's a mechanical screen.

Usage:
    python analyze.py                              # default stock list
    python analyze.py TICKER1 TICKER2 ...          # ad-hoc symbols
    python analyze.py --include-indices            # stocks + default indices
    python analyze.py --indices-only               # just the index list
    python analyze.py NIFTY50 BANKNIFTY RELIANCE   # mixed is fine
    python analyze.py --csv out.csv --md out.md
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional

import numpy as np
import pandas as pd
import yfinance as yf

# ---------------------------------------------------------------------------
# Default stock universe (NSE symbols, .NS suffix added automatically)
# ---------------------------------------------------------------------------
DEFAULT_TICKERS = [
    "HINDCOPPER", "DATAPATTNS", "BEL", "VEDL", "SOLARINDS", "SBIN", "TITAN",
    "HINDALCO", "WAAREEENER", "KEC", "TATASTEEL", "ABB", "APOLLOHOSP",
    "ADANIPORTS", "PARADEEP", "CUMMINSIND", "GRSE", "JSWINFRA", "ADANIPOWER",
    "CGPOWER", "ZENTEC", "HAL", "ZOMATO", "BIOCON", "RELIANCE", "M&M",
    "BEML", "TATAPOWER", "DRREDDY", "LT", "GPPL", "COCHINSHIP", "ULTRACEMCO",
    "NTPCGREEN", "PARAS", "BAJFINANCE", "MAZDOCK", "ICICIBANK", "TATAMOTORS",
    "GODREJCP", "MAXHEALTH", "ADANIENT", "JSWENERGY", "TATAELXSI", "ANANTRAJ",
    "PERSISTENT", "PREMIERENE", "KRSNAA", "ZENSARTECH", "KAYNES", "COLPAL",
    "VBL", "CYIENT",
]

# ---------------------------------------------------------------------------
# NSE indices — friendly name -> Yahoo symbol
# ---------------------------------------------------------------------------
NSE_INDICES = {
    "NIFTY50":       "^NSEI",
    "BANKNIFTY":     "^NSEBANK",
    "NIFTYIT":       "^CNXIT",
    "NIFTYAUTO":     "^CNXAUTO",
    "NIFTYPHARMA":   "^CNXPHARMA",
    "NIFTYFMCG":     "^CNXFMCG",
    "NIFTYMETAL":    "^CNXMETAL",
    "NIFTYREALTY":   "^CNXREALTY",
    "NIFTYENERGY":   "^CNXENERGY",
    "NIFTYINFRA":    "^CNXINFRA",
    "NIFTYPSUBANK":  "^CNXPSUBANK",
    "NIFTYMIDCAP":   "^NSEMDCP50",
    "INDIAVIX":      "^INDIAVIX",
}

DEFAULT_INDICES = [
    "NIFTY50", "BANKNIFTY", "NIFTYIT", "NIFTYAUTO", "NIFTYPHARMA",
    "NIFTYFMCG", "NIFTYMETAL", "NIFTYREALTY", "NIFTYENERGY",
    "NIFTYINFRA", "NIFTYMIDCAP",
]

# Stock-specific symbol overrides (renames, encoding quirks)
SYMBOL_OVERRIDES = {
    "ZOMATO": "ETERNAL.NS",   # Zomato Ltd renamed to Eternal Ltd in 2025
    "M&M":    "M%26M.NS",     # ampersand needs URL-encoding for Yahoo
}


def is_index(symbol: str) -> bool:
    return symbol.upper() in NSE_INDICES


def to_yahoo(symbol: str) -> str:
    s = symbol.upper()
    if s in NSE_INDICES:
        return NSE_INDICES[s]
    if symbol in SYMBOL_OVERRIDES:
        return SYMBOL_OVERRIDES[symbol]
    return f"{symbol}.NS"


def validate_nse_only(symbols: list[str]) -> list[str]:
    """Reject obvious non-NSE inputs. Returns cleaned list; warns on rejects."""
    bad_suffixes = (".US", ".L", ".HK", ".TO", "-USD", "=X", "=F")
    cleaned = []
    for s in symbols:
        up = s.upper()
        if any(up.endswith(suf) for suf in bad_suffixes):
            print(f"  ! skipping non-NSE symbol: {s}", file=sys.stderr)
            continue
        cleaned.append(s)
    return cleaned


# ---------------------------------------------------------------------------
# Indicators
# ---------------------------------------------------------------------------
def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def macd(series: pd.Series):
    ema12 = series.ewm(span=12, adjust=False).mean()
    ema26 = series.ewm(span=26, adjust=False).mean()
    line = ema12 - ema26
    signal = line.ewm(span=9, adjust=False).mean()
    return line, signal


# ---------------------------------------------------------------------------
# Per-symbol analysis
# ---------------------------------------------------------------------------
@dataclass
class Result:
    ticker: str
    kind: str                      # "stock" or "index"
    price: Optional[float]
    return_1y_pct: Optional[float]
    sma50: Optional[float]
    sma200: Optional[float]
    rsi14: Optional[float]
    macd_hist: Optional[float]
    pct_from_52w_high: Optional[float]
    pct_from_52w_low: Optional[float]
    annualized_vol_pct: Optional[float]
    score: int
    recommendation: str
    notes: str


def _empty(symbol: str, kind: str, note: str) -> Result:
    return Result(symbol.upper(), kind, None, None, None, None, None, None,
                  None, None, None, 0, "NO DATA", note)


def analyze_one(symbol: str) -> Result:
    kind = "index" if is_index(symbol) else "stock"
    yh = to_yahoo(symbol)

    try:
        df = yf.download(
            yh, period="1y", interval="1d",
            progress=False, auto_adjust=True, threads=False,
        )
    except Exception as e:
        return _empty(symbol, kind, f"download error: {e}")

    if df is None or df.empty or "Close" not in df:
        return _empty(symbol, kind, f"no rows for {yh}")

    close = df["Close"].squeeze().dropna()
    if len(close) < 50:
        return _empty(symbol, kind, f"only {len(close)} rows")

    volume = df["Volume"].squeeze().dropna() if "Volume" in df else pd.Series(dtype=float)

    price = float(close.iloc[-1])
    first = float(close.iloc[0])
    ret_1y = (price / first - 1.0) * 100.0

    sma50_series  = close.rolling(50).mean()
    sma200_series = close.rolling(200).mean()
    sma50  = float(sma50_series.iloc[-1])
    sma200 = float(sma200_series.iloc[-1]) if sma200_series.notna().any() else float("nan")

    # SMA50 slope over the last 20 sessions
    sma50_slope = float("nan")
    if sma50_series.notna().sum() >= 20:
        sma50_slope = float(sma50_series.iloc[-1] - sma50_series.iloc[-20])

    rsi14 = float(rsi(close).iloc[-1])
    macd_line, macd_sig = macd(close)
    macd_hist_series = macd_line - macd_sig
    macd_hist = float(macd_hist_series.iloc[-1])
    macd_hist_prev = float(macd_hist_series.iloc[-2]) if len(macd_hist_series) >= 2 else macd_hist

    high_52 = float(close.max())
    low_52  = float(close.min())
    from_high = (price / high_52 - 1.0) * 100.0   # <= 0
    from_low  = (price / low_52  - 1.0) * 100.0   # >= 0

    daily_ret = close.pct_change().dropna()
    ann_vol = float(daily_ret.std() * np.sqrt(252) * 100.0)

    # ---- transparent scoring rules ----
    score = 0
    notes = []

    # --- Trend structure ---
    if not np.isnan(sma200) and price > sma200:
        score += 2; notes.append("price>SMA200")
    elif not np.isnan(sma200):
        score -= 2; notes.append("price<SMA200")

    if price > sma50:
        score += 1; notes.append("price>SMA50")
    else:
        score -= 1; notes.append("price<SMA50")

    if not np.isnan(sma200) and sma50 > sma200:
        score += 1; notes.append("golden posture")
    elif not np.isnan(sma200):
        score -= 1; notes.append("death posture")

    if not np.isnan(sma50_slope):
        if sma50_slope > 0:
            score += 1; notes.append("SMA50 rising")
        else:
            score -= 1; notes.append("SMA50 falling")

    # --- Momentum ---
    if macd_hist > 0 and macd_hist > macd_hist_prev:
        score += 2; notes.append("MACD+ accelerating")
    elif macd_hist > 0:
        score += 1; notes.append("MACD+ fading")
    else:
        score -= 1; notes.append("MACD-")

    if 55 <= rsi14 <= 70:
        score += 1; notes.append(f"RSI {rsi14:.0f} healthy")
    elif rsi14 > 75:
        score -= 1; notes.append(f"RSI {rsi14:.0f} overbought")
    elif rsi14 < 30:
        score -= 1; notes.append(f"RSI {rsi14:.0f} oversold")

    # --- Performance ---
    if ret_1y > 60:
        score += 2; notes.append("1y return >60%")
    elif ret_1y > 30:
        score += 1; notes.append("1y return >30%")
    elif ret_1y < -10:
        score -= 1; notes.append("1y return <-10%")

    # --- Drawdown from 52w high ---
    if from_high > -5:
        score += 2; notes.append("within 5% of 52w high")
    elif from_high > -10:
        score += 1; notes.append("within 10% of 52w high")
    elif from_high < -40:
        score -= 2; notes.append(">40% off high")
    elif from_high < -25:
        score -= 1; notes.append(">25% off high")

    # --- Volume confirmation (stocks only; indices have no meaningful volume) ---
    if kind == "stock" and len(volume) >= 50:
        vol20 = float(volume.rolling(20).mean().iloc[-1])
        vol50 = float(volume.rolling(50).mean().iloc[-1])
        if vol50 > 0 and vol20 > vol50:
            score += 1; notes.append("volume rising")

    # --- Volatility penalty ---
    if ann_vol > 50:
        score -= 1; notes.append(f"vol {ann_vol:.0f}% high")

    # --- Label ---
    if score >= 7:
        rec = "BUY"
    elif score >= 3:
        rec = "ACCUMULATE"
    elif score >= -1:
        rec = "HOLD"
    else:
        rec = "AVOID"

    return Result(
        ticker=symbol.upper(),
        kind=kind,
        price=round(price, 2),
        return_1y_pct=round(ret_1y, 1),
        sma50=round(sma50, 2),
        sma200=round(sma200, 2) if not np.isnan(sma200) else None,
        rsi14=round(rsi14, 1),
        macd_hist=round(macd_hist, 2),
        pct_from_52w_high=round(from_high, 1),
        pct_from_52w_low=round(from_low, 1),
        annualized_vol_pct=round(ann_vol, 1),
        score=score,
        recommendation=rec,
        notes="; ".join(notes),
    )


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------
def build_symbol_list(args) -> list[str]:
    if args.indices_only:
        return list(DEFAULT_INDICES)
    syms = list(args.tickers) if args.tickers else list(DEFAULT_TICKERS)
    if args.include_indices:
        syms = list(DEFAULT_INDICES) + syms
    return syms


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tickers", nargs="*", help="NSE symbols (no .NS) or index names")
    ap.add_argument("--csv", help="write full table as CSV")
    ap.add_argument("--md",  help="write markdown report")
    ap.add_argument("--include-indices", action="store_true",
                    help="prepend default NSE indices to the run")
    ap.add_argument("--indices-only", action="store_true",
                    help="run only the default NSE index list")
    args = ap.parse_args()

    symbols = validate_nse_only(build_symbol_list(args))

    rows = []
    for i, t in enumerate(symbols, 1):
        print(f"[{i:>3}/{len(symbols)}] {t}", file=sys.stderr, flush=True)
        rows.append(asdict(analyze_one(t)))

    df = pd.DataFrame(rows)
    rec_order = ["BUY", "ACCUMULATE", "HOLD", "AVOID", "NO DATA"]
    df["__recrank"] = df["recommendation"].map({r: i for i, r in enumerate(rec_order)})
    df = df.sort_values(["__recrank", "score"], ascending=[True, False]).drop(columns="__recrank")

    pd.set_option("display.max_rows", None)
    pd.set_option("display.width", 200)
    print(df[["ticker", "kind", "price", "return_1y_pct", "rsi14",
              "pct_from_52w_high", "score", "recommendation"]].to_string(index=False))

    if args.csv:
        df.to_csv(args.csv, index=False)
        print(f"\nWrote {args.csv}", file=sys.stderr)

    if args.md:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M")
        with open(args.md, "w") as f:
            f.write(f"# NSE Trend Report — {ts}\n\n")
            f.write("_Mechanical technical screen over NSE stocks and indices. "
                    "Not financial advice._\n\n")

            for kind_label, kind_key in [("Indices", "index"), ("Stocks", "stock")]:
                kind_df = df[df["kind"] == kind_key]
                if kind_df.empty:
                    continue
                f.write(f"# {kind_label}\n\n")
                for rec in rec_order:
                    sub = kind_df[kind_df["recommendation"] == rec]
                    if sub.empty:
                        continue
                    f.write(f"## {rec} ({len(sub)})\n\n")
                    f.write(sub[["ticker", "price", "return_1y_pct", "rsi14",
                                 "pct_from_52w_high", "score", "notes"]]
                            .to_markdown(index=False))
                    f.write("\n\n")
        print(f"Wrote {args.md}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
