#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cédric Bosdonnat <cedric.bosdonnat@gmail.com>
#
# SPDX-License-Identifier: MIT

set -euo pipefail

COUNTRIES=("fr" "es" "pt" "it")
# Last successful extraction of each country, kept between the runs (see the
# workflow cache) to fall back on when a data source is unreachable.
# For each country: $CACHE_DIR/<code>/ holds the KML files and
# $CACHE_DIR/<code>.date the date they were extracted on.
CACHE_DIR="${CACHE_DIR:-cache}"
ERROR_LOG="$(mktemp)"
HAS_ERROR=0

cleanup() {
  rm -f "$ERROR_LOG"
}
trap cleanup EXIT

for code in "${COUNTRIES[@]}"; do
  mkdir -p "out/$code"
done
mkdir -p "$CACHE_DIR"

cp -r docs/README.md out/

for code in "${COUNTRIES[@]}"; do
  script="$code.py"
  out_dir="out/$code"
  tmp_out="$(mktemp)"
  # Generate in a staging directory so that a failure never leaves partial files
  stage_dir="$(mktemp -d)"
  stale=0

  if python3 "$script" -o "$stage_dir" >"$tmp_out" 2>&1; then
    extracted_on="$(date -u '+%Y-%m-%d %H:%M UTC')"
    cp -r "$stage_dir"/. "$out_dir"/
    # Remember this extraction for the next runs
    rm -rf "${CACHE_DIR:?}/$code"
    mkdir -p "$CACHE_DIR/$code"
    cp -r "$stage_dir"/. "$CACHE_DIR/$code"/
    echo "$extracted_on" > "$CACHE_DIR/$code.date"
  else
    HAS_ERROR=1
    {
      echo "=== $script failed ==="
      cat "$tmp_out"
      echo ""
    } >> "$ERROR_LOG"
    if [ -d "$CACHE_DIR/$code" ] && [ -f "$CACHE_DIR/$code.date" ]; then
      stale=1
      extracted_on="$(cat "$CACHE_DIR/$code.date")"
      cp -r "$CACHE_DIR/$code"/. "$out_dir"/
      echo "$script failed: reusing the files extracted on $extracted_on" >> "$tmp_out"
    else
      extracted_on=""
      echo "$script failed: no previous extraction to reuse" >> "$tmp_out"
    fi
  fi
  cat "$tmp_out"
  rm -rf "$tmp_out" "$stage_dir"

  {
    echo ""
    echo "## $code"
    echo ""
    if [ -f "docs/$code.md" ]; then
      cat "docs/$code.md"
      echo ""
    fi
    if [ "$stale" -eq 1 ]; then
      echo "**Warning:** the latest extraction failed, the files below are from the previous successful extraction on $extracted_on."
      echo ""
    elif [ -z "$extracted_on" ]; then
      echo "**Warning:** the extraction failed and no previous data is available."
      echo ""
    fi
    for path in "$out_dir"/*; do
      [ -e "$path" ] || continue
      file="$(basename "$path")"
      # grep -c prints 0 but exits with 1 when there is no match
      count="$(grep -c "<Placemark>" "$path" || true)"
      unit="bookmarks"
      if [ "$count" -eq 1 ]; then unit="bookmark"; fi
      echo "* [$file]($code/$file) ($count $unit, extracted on $extracted_on)"
    done
    echo ""
  } >> out/README.md
done

cat out/README.md

if [ "$HAS_ERROR" -ne 0 ]; then
  echo "has_errors=true" >> "$GITHUB_OUTPUT"
  {
    echo "error_body<<EOF"
    cat "$ERROR_LOG"
    echo "EOF"
  } >> "$GITHUB_OUTPUT"
else
  echo "has_errors=false" >> "$GITHUB_OUTPUT"
fi
