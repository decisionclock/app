#!/bin/bash
# Downloads the CrunchCo contest dataset (MIT, InterSystems) at a pinned commit
# into data/contest/. The CSV files are not committed to this repository.
set -euo pipefail
cd "$(dirname "$0")/.."

REPO=https://github.com/isc-chlangle/sc-developer-contest-setup.git
COMMIT=90f15b90705043aab2cd79092db925acc3604a62
DEST=data/contest
EXPECTED_FILES=17

if [ "$(find "$DEST" -name '*.csv' 2>/dev/null | wc -l | tr -d ' ')" = "$EXPECTED_FILES" ] && [ "$(cat "$DEST/.commit" 2>/dev/null)" = "$COMMIT" ]; then
  echo "Dataset already present in $DEST (commit ${COMMIT:0:7})."
  exit 0
fi

tmp=$(mktemp -d "${TMPDIR:-/tmp}/decisionclock-data.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
git init -q "$tmp"
git -C "$tmp" remote add origin "$REPO"
git -C "$tmp" fetch -q --depth 1 origin "$COMMIT"
git -C "$tmp" checkout -q FETCH_HEAD

mkdir -p "$DEST"
cp "$tmp"/dataset/*.csv "$DEST"/
echo "$COMMIT" > "$DEST/.commit"

count=$(find "$DEST" -name '*.csv' | wc -l | tr -d ' ')
if [ "$count" != "$EXPECTED_FILES" ]; then
  echo "Expected $EXPECTED_FILES CSV files, found $count." >&2
  exit 1
fi
echo "Fetched $count CSV files into $DEST (commit ${COMMIT:0:7})."
