#!/usr/bin/env bash
set -euo pipefail

REPO_SOURCE="${1:-$(pwd)}"
MODE="${2:-docker}"
PYTHON_BIN="${PYTHON:-$(command -v python3 || true)}"

if ! git -C "$REPO_SOURCE" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "ERROR: $REPO_SOURCE is not a git repository. Run git init and commit required files first."
  exit 1
fi

if [ -n "$(git -C "$REPO_SOURCE" status --porcelain)" ]; then
  echo "ERROR: git working tree is dirty in $REPO_SOURCE. Commit or stash changes first."
  git -C "$REPO_SOURCE" status --short
  exit 1
fi

TMP_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

echo "Cloning $REPO_SOURCE into $TMP_DIR/repo ..."
git clone "$REPO_SOURCE" "$TMP_DIR/repo"
cd "$TMP_DIR/repo"

START_TS="$(date +%s)"
if [ "$MODE" = "local" ]; then
  if [ -z "$PYTHON_BIN" ]; then
    echo "ERROR: python3/PYTHON not found for local fresh-clone check."
    exit 1
  fi
  make local PYTHON="$PYTHON_BIN"
else
  make run
fi
END_TS="$(date +%s)"

ELAPSED=$((END_TS - START_TS))
echo "Elapsed time: ${ELAPSED}s (limit: 180s)"
if [ "$ELAPSED" -ge 180 ]; then
  echo "FAIL: Fresh clone run exceeded 3 minutes (${ELAPSED}s)."
  exit 1
fi
echo "PASS: Fresh clone check completed in ${ELAPSED}s."
