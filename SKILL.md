---
name: stock-trend-analyzer
description: |
  Use this skill whenever the user asks about 1-year price trends, technical
  setup, or buy/hold/avoid recommendations for Indian NSE stocks OR NSE
  indices (NIFTY 50, BANK NIFTY, NIFTY IT, sector indices, etc.). Triggers on
  phrases like "analyze these tickers", "screen my watchlist", "how's nifty
  looking", "run the index screen", or any explicit list of NSE symbols /
  index names. The skill runs a rule-based technical screen over 1y of daily
  data (SMA50/SMA200 + slope, RSI14, MACD histogram + acceleration, 52w
  range, 1y return, volatility, volume for stocks) and emits BUY /
  ACCUMULATE / HOLD / AVOID labels with a transparent score and notes.
  NSE-only by design — rejects US / crypto / forex / other exchanges.
  Output is a markdown report saved to ~/.hermes/reports/. Do NOT use for
  intraday calls, options, or anything that requires fundamentals — this is
  purely technical.
version: 0.2.0
license: MIT
---

# stock-trend-analyzer

A Hermes skill that screens NSE stocks and/or NSE indices over the past year
and returns a transparent BUY / ACCUMULATE / HOLD / AVOID label for each.

## When to use

- User pastes a list of NSE stock symbols and asks "should I buy these?"
- User asks about NSE indices — "how's NIFTY IT looking?", "screen the sector indices"
- User says "run my watchlist" / "weekly screen" / "trend report"
- Mixed requests are fine: `NIFTY50 BANKNIFTY RELIANCE BEL` all in one run

## When NOT to use

- US stocks, crypto, forex, BSE-only names — the script is NSE-only and will
  reject obvious non-NSE inputs
- Fundamentals questions (P/E, earnings, management) — technical only
- Intraday or options strategies

## How it works

1. Activate the venv: `source ~/.hermes/skills/stock-trend-analyzer/venv/bin/activate`
2. Run one of:
   - `python scripts/analyze.py --md ~/.hermes/reports/report-$(date +%F).md` — default stock watchlist
   - `python scripts/analyze.py --indices-only --md ...` — just NSE indices
   - `python scripts/analyze.py --include-indices --md ...` — indices + stocks
   - `python scripts/analyze.py NIFTY50 BANKNIFTY RELIANCE --md ...` — ad-hoc mixed
3. Read the generated markdown. It's split into an **Indices** section and a
   **Stocks** section, each with BUY / ACCUMULATE / HOLD / AVOID subsections.
4. Present a concise summary to the user: indices first (macro posture),
   then BUY stocks, then ACCUMULATE, then anything notable in HOLD/AVOID.
   Always include the disclaimer "mechanical screen, not financial advice".

## Supported indices

Friendly name → Yahoo symbol (handled automatically by the script):

| Friendly name   | Yahoo symbol   |
|-----------------|----------------|
| NIFTY50         | ^NSEI          |
| BANKNIFTY       | ^NSEBANK       |
| NIFTYIT         | ^CNXIT         |
| NIFTYAUTO       | ^CNXAUTO       |
| NIFTYPHARMA     | ^CNXPHARMA    |
| NIFTYFMCG       | ^CNXFMCG       |
| NIFTYMETAL      | ^CNXMETAL      |
| NIFTYREALTY     | ^CNXREALTY     |
| NIFTYENERGY     | ^CNXENERGY     |
| NIFTYINFRA      | ^CNXINFRA      |
| NIFTYPSUBANK    | ^CNXPSUBANK    |
| NIFTYMIDCAP     | ^NSEMDCP50     |
| INDIAVIX        | ^INDIAVIX      |

## Setup (one-time)

```bash
SKILL_DIR="$HOME/.hermes/skills/stock-trend-analyzer"
python -m venv "$SKILL_DIR/venv"
source "$SKILL_DIR/venv/bin/activate"
pip install --quiet yfinance pandas numpy tabulate
mkdir -p "$HOME/.hermes/reports"
```

## Scoring rules (transparent, edit freely)

### Trend structure

| Signal                              | Points |
|-------------------------------------|--------|
| price > SMA200                      | +2     |
| price < SMA200                      | -2     |
| price > SMA50                       | +1     |
| price < SMA50                       | -1     |
| SMA50 > SMA200 (golden posture)     | +1     |
| SMA50 < SMA200 (death posture)      | -1     |
| SMA50 rising over last 20 sessions  | +1     |
| SMA50 falling over last 20 sessions | -1     |

### Momentum

| Signal                            | Points |
|-----------------------------------|--------|
| MACD histogram > 0 AND rising     | +2     |
| MACD histogram > 0 but falling    | +1     |
| MACD histogram < 0                | -1     |
| RSI 55–70 (healthy)               | +1     |
| RSI > 75 (overbought)             | -1     |
| RSI < 30 (oversold)               | -1     |

### Performance

| Signal                            | Points |
|-----------------------------------|--------|
| 1y return > 60%                   | +2     |
| 1y return > 30%                   | +1     |
| 1y return < -10%                  | -1     |

### 52-week drawdown

| Signal                            | Points |
|-----------------------------------|--------|
| within 5% of 52w high             | +2     |
| within 10% of 52w high            | +1     |
| more than 25% off 52w high        | -1     |
| more than 40% off 52w high        | -2     |

### Volume and volatility

| Signal                                     | Points |
|--------------------------------------------|--------|
| 20d avg volume > 50d avg volume (stocks)   | +1     |
| annualized volatility > 50%                | -1     |

Volume is only scored for stocks (indices don't have meaningful volume on Yahoo).

### Labels

| Score       | Label       |
|-------------|-------------|
| ≥ 7         | BUY         |
| 3 to 6      | ACCUMULATE  |
| -1 to 2     | HOLD        |
| ≤ -2        | AVOID       |
