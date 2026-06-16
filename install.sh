#!/usr/bin/env bash
#
# MCP-DES installer + self-test.
#
# Creates a virtual environment, installs MCP-DES (with dev + LLM extras), and
# runs the offline self-test so you can confirm a reproducible install in one
# step. Pass --with-llm to also run the LLM benchmark (needs an API key).
#
#   ./install.sh              # install + Tier-1 (offline) self-test
#   ./install.sh --with-llm   # also run the Tier-2 LLM benchmark
#
# Windows (PowerShell): create the venv, then
#   python -m venv venv; venv\Scripts\Activate.ps1
#   pip install -e ".[dev,llm]"; python selftest.py
#
set -euo pipefail

cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
VENV_DIR="${VENV_DIR:-venv}"
WITH_LLM=""
for arg in "$@"; do
  [ "$arg" = "--with-llm" ] && WITH_LLM="--with-llm"
done

echo "==> Using interpreter: $($PYTHON --version 2>&1) ($PYTHON)"

if [ ! -d "$VENV_DIR" ]; then
  echo "==> Creating virtual environment in ./$VENV_DIR"
  "$PYTHON" -m venv "$VENV_DIR"
fi

# shellcheck disable=SC1090
source "$VENV_DIR/bin/activate"

echo "==> Upgrading pip"
python -m pip install --quiet --upgrade pip

echo "==> Installing MCP-DES (editable, with dev + llm extras)"
pip install --quiet -e ".[dev,llm]"

echo "==> Running self-test"
python selftest.py $WITH_LLM

echo
echo "==> Done. Activate the environment with:  source $VENV_DIR/bin/activate"
