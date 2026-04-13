# Stock Trend Analyzer — Hermes Agent skill

A Hermes Agent skill + Python script that screens 52 NSE tickers (or any list
you give it) over the past year and returns BUY / ACCUMULATE / HOLD / AVOID
labels with a transparent rule-based score.

> ⚠️ Mechanical technical screen. **Not financial advice.** Do your own
> research before risking money.

---

## 1. Install Hermes Agent on Arch Linux

Hermes' installer assumes a few things are already on the system. On Arch:

```bash
# Base prerequisites
sudo pacman -S --needed git python python-pip nodejs npm ripgrep ffmpeg curl base-devel

# Hermes wants Python 3.11 specifically. Arch ships 3.13, so install 3.11
# from the AUR (use your favourite helper):
yay -S python311
# or: paru -S python311
# (manual: git clone https://aur.archlinux.org/python311.git && cd python311 && makepkg -si)

# Now run the official one-liner installer
curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh | bash

# Reload your shell so the `hermes` command is on PATH
source ~/.bashrc        # or ~/.zshrc / fish_add_path $HOME/.local/bin
hermes version
hermes doctor
```

If `hermes doctor` complains it can't find Python 3.11, point it at the AUR
build explicitly:

```bash
hermes config set python.executable /usr/bin/python3.11
```

Configure an LLM provider (any of OpenRouter, Anthropic direct, a local
Ollama, etc.):

```bash
hermes model      # interactive picker
# or non-interactive:
echo 'ANTHROPIC_API_KEY=sk-ant-...' >> ~/.hermes/.env
hermes config set provider anthropic
hermes config set model    anthropic/claude-sonnet-4-6
```

Smoke test:

```bash
hermes chat -q "hello, list your enabled tools"
```

---

## 2. Install this skill (one command)

From inside the unzipped bundle:

```bash
./install.sh
```

That script:

1. Picks `python3.11` if available, else `python3` (override with `PYTHON=python3.12 ./install.sh`).
2. Creates `~/.hermes/skills/stock-trend-analyzer/` and copies `SKILL.md` + `scripts/analyze.py` into it.
3. Creates a dedicated **Python venv** at `~/.hermes/skills/stock-trend-analyzer/venv` and installs `yfinance`, `pandas`, `numpy`, `tabulate` into it (so it never collides with system Python or other Hermes skills).
4. Writes a convenience launcher at `~/.hermes/skills/stock-trend-analyzer/run.sh` that activates the venv and runs the analyzer with sensible defaults.
5. Creates `~/.hermes/reports/` for the generated reports.
6. Calls `hermes skills reload` so Hermes picks up the new skill immediately.

If you'd rather do it by hand:

```bash
SKILL_DIR="$HOME/.hermes/skills/stock-trend-analyzer"
mkdir -p "$SKILL_DIR/scripts" "$HOME/.hermes/reports"
cp SKILL.md           "$SKILL_DIR/SKILL.md"
cp scripts/analyze.py "$SKILL_DIR/scripts/analyze.py"

python3.11 -m venv "$SKILL_DIR/venv"
source "$SKILL_DIR/venv/bin/activate"
pip install --upgrade pip
pip install yfinance pandas numpy tabulate
deactivate

hermes skills reload
```

Verify Hermes sees the skill:

```bash
hermes chat -q "/skills" | grep stock-trend
```

---

## 3. Run it once, manually

Two ways:

**A. Directly via the launcher (no LLM in the loop, fastest, costs nothing):**

```bash
~/.hermes/skills/stock-trend-analyzer/run.sh                  # full default watchlist
~/.hermes/skills/stock-trend-analyzer/run.sh RELIANCE BEL     # ad-hoc subset
```

The launcher activates the venv, runs the analyzer, and writes both
`report-YYYY-MM-DD.md` and `report-YYYY-MM-DD.csv` into `~/.hermes/reports/`.

Or call the script directly if you want non-default flags:

```bash
source ~/.hermes/skills/stock-trend-analyzer/venv/bin/activate
python ~/.hermes/skills/stock-trend-analyzer/scripts/analyze.py \
    --md ~/.hermes/reports/report-$(date +%F).md
```

**B. Through the agent (so it summarises and can deliver to Telegram/etc):**

```bash
hermes chat -q "Run the stock-trend-analyzer skill on my default watchlist and give me the top BUY and AVOID names with one-line reasons."
```

---

## 4. Schedule it

You have **two** good options. Pick whichever fits.

### Option A — Hermes built-in cron (recommended)

Hermes ships with a natural-language scheduler that ties into the messaging
gateway, so the report can land in Telegram/Discord/email automatically.

```bash
hermes
```

then inside the chat:

```
Every Saturday at 8:00 AM IST, run the stock-trend-analyzer skill on my
default watchlist and send me the BUY and ACCUMULATE list with one-line
reasons. Save the full report to ~/.hermes/reports/.
```

Hermes registers the job; check it with `/cron list` inside the chat or
`hermes cron list` from the shell.

### Option B — systemd timer (no LLM cost, pure script)

Create `~/.config/systemd/user/stock-trend.service`:

```ini
[Unit]
Description=NSE 1y trend screen

[Service]
Type=oneshot
ExecStart=%h/.hermes/skills/stock-trend-analyzer/run.sh
```

And `~/.config/systemd/user/stock-trend.timer`:

```ini
[Unit]
Description=Weekly NSE trend screen (Sat 08:00)

[Timer]
OnCalendar=Sat *-*-* 08:00:00
Persistent=true

[Install]
WantedBy=timers.target
```

Enable:

```bash
systemctl --user daemon-reload
systemctl --user enable --now stock-trend.timer
systemctl --user list-timers | grep stock-trend
```

To make it run when you're logged out:

```bash
sudo loginctl enable-linger "$USER"
```

### Option C — plain cron

```bash
crontab -e
# Every Saturday 08:00
0 8 * * 6 $HOME/.hermes/skills/stock-trend-analyzer/run.sh
```

---

## 5. What you get

```
ticker      price  return_1y_pct  rsi14  pct_from_52w_high  score recommendation
RELIANCE   1402.5           18.4   58.2               -3.1      6           BUY
BEL         412.0           34.7   62.1               -5.0      7           BUY
...
HINDCOPPER  238.0          -22.1   38.0              -34.5     -4           AVOID
```

…plus a per-recommendation markdown report under `~/.hermes/reports/`.

---

## 6. Tweaking

- **Change the universe**: edit `DEFAULT_TICKERS` at the top of
  `scripts/analyze.py`, or pass tickers on the CLI.
- **Change the rules**: the scoring block in `analyze_one()` is intentionally
  short and explicit. Bump weights, add ATR, add volume, whatever.
- **Different exchange**: change `to_yahoo()` — `.NS` is NSE, `.BO` is BSE,
  drop the suffix entirely for US tickers.
- **Symbol renames**: add to `SYMBOL_OVERRIDES` (Zomato → Eternal is already
  handled).

---

## 7. Disclaimer

This is a mechanical pattern-matcher on price history. It has zero knowledge
of fundamentals, news, sector rotation, your tax situation, or your risk
tolerance. Use it as a *first-pass filter* on a watchlist, not as a trade
trigger. Past performance doesn't predict future returns. Markets can stay
irrational longer than you can stay solvent.
