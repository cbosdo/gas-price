#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cédric Bosdonnat <cedric.bosdonnat@gmail.com>
#
# SPDX-License-Identifier: MIT

set -euo pipefail

COUNTRIES=("fr" "es" "pt" "it")
ERROR_LOG="$(mktemp)"
HAS_ERROR=0

cleanup() {
  rm -f "$ERROR_LOG"
}
trap cleanup EXIT

for code in "${COUNTRIES[@]}"; do
  mkdir -p "out/$code"
done

cp -r docs/README.md out/

for code in "${COUNTRIES[@]}"; do
  script="$code.py"
  out_dir="out/$code"
  tmp_out="$(mktemp)"

  if ! python3 "$script" -o "$out_dir" >"$tmp_out" 2>&1; then
    HAS_ERROR=1
    {
      echo "=== $script failed ==="
      cat "$tmp_out"
      echo ""
    } >> "$ERROR_LOG"
  fi
  cat "$tmp_out"
  rm -f "$tmp_out"

  {
    echo ""
    echo "## $code"
    echo ""
    if [ -f "docs/$code.md" ]; then
      cat "docs/$code.md"
      echo ""
    fi
    for path in "$out_dir"/*; do
      [ -e "$path" ] || continue
      file="$(basename "$path")"
      # grep -c prints 0 but exits with 1 when there is no match
      count="$(grep -c "<Placemark>" "$path" || true)"
      unit="bookmarks"
      if [ "$count" -eq 1 ]; then unit="bookmark"; fi
      echo "* [$file]($code/$file) ($count $unit)"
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
