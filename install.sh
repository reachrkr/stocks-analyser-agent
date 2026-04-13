#!/usr/bin/env bash
# One-shot installer for the stock-trend-analyzer Hermes skill.
# Creates a Python venv, installs deps, copies files into ~/.hermes/skills/,
# and verifies the script runs.
#
# Usage:
#   ./install.sh                 # uses python3.11 if present, else python3
#   PYTHON=python3.12 ./install.sh

set -euo pipefail

SKILL_NAME="stock-trend-analyzer"
SKILL_DIR="$HOME/.hermes/skills/$SKILL_NAME"
VENV_DIR="$SKILL_DIR/venv"
REPORTS_DIR="$HOME/.hermes/reports"
SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
eval "$(pyenv init -)"
# Pick a Python interpreter -----------------------------------------------
PYTHON="${PYTHON:-}"
if [[ -z "$PYTHON" ]]; then
    if command -v python3.11 >/dev/null 2>&1; then
        PYTHON=python3.11
    elif command -v python3 >/dev/null 2>&1; then
        PYTHON=python3
    else
        echo "ERROR: no python3 found on PATH" >&2
        exit 1
    fi
fi
echo "==> Using interpreter: $($PYTHON --version) ($(command -v $PYTHON))"

# Layout -------------------------------------------------------------------
echo "==> Creating $SKILL_DIR"
mkdir -p "$SKILL_DIR/scripts" "$REPORTS_DIR"

echo "==> Copying skill files"
cp "$SRC_DIR/SKILL.md"            "$SKILL_DIR/SKILL.md"
cp "$SRC_DIR/analyze.py"  "$SKILL_DIR/scripts/analyze.py"
chmod +x "$SKILL_DIR/scripts/analyze.py"

# Venv ---------------------------------------------------------------------
if [[ ! -d "$VENV_DIR" ]]; then
    echo "==> Creating venv at $VENV_DIR"
    "$PYTHON" -m venv "$VENV_DIR"
else
    echo "==> Reusing existing venv at $VENV_DIR"
fi

# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

echo "==> Upgrading pip + installing deps (yfinance, pandas, numpy, tabulate)"
pip install --quiet --upgrade pip
pip install --quiet --upgrade yfinance pandas numpy tabulate

# Smoke test ---------------------------------------------------------------
echo "==> Running import smoke test"
python - <<'PY'
import yfinance, pandas, numpy, tabulate
print("    yfinance =", yfinance.__version__)
print("    pandas   =", pandas.__version__)
print("    numpy    =", numpy.__version__)
PY

deactivate

# Convenience launcher -----------------------------------------------------
LAUNCHER="$SKILL_DIR/run.sh"
cat > "$LAUNCHER" <<EOF
#!/usr/bin/env bash
# Auto-generated launcher. Activates the skill venv and runs analyze.py.
# Pass any tickers as arguments; with none, the built-in default list is used.
set -euo pipefail
source "$VENV_DIR/bin/activate"
DATE=\$(date +%F)
exec python "$SKILL_DIR/scripts/analyze.py" \\
    --md  "$REPORTS_DIR/report-\$DATE.md" \\
    --csv "$REPORTS_DIR/report-\$DATE.csv" \\
    "\$@"
EOF
chmod +x "$LAUNCHER"
echo "==> Wrote launcher: $LAUNCHER"

# Tell Hermes to re-scan, if it's installed --------------------------------
if command -v hermes >/dev/null 2>&1; then
    echo "==> Asking Hermes to reload skills"
    hermes skills reload || echo "    (reload failed — restart hermes manually)"
else
    echo "==> Hermes not on PATH yet; skill files are in place for when it is."
fi

cat <<EOF

================================================================
  Done.

  Run manually:
      $LAUNCHER RELIANCE BEL HINDCOPPER          # ad-hoc
      $LAUNCHER                                  # full default watchlist

  Reports land in:
      $REPORTS_DIR/

  Schedule weekly via systemd:
      see README.md, section "Schedule it"
================================================================
EOF
