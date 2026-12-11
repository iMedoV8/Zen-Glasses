#!/usr/bin/env bash
# Make the PDF backup of the deck: one page per slide, each slide's final frame.
# Uses headless Google Chrome (or Chromium) to print index.html?print.
# Usage: presentation/tools/make_pdf.sh   → writes presentation/out/deck.pdf
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
out="$here/out"
mkdir -p "$out"
chrome="${CHROME:-}"
if [[ -z "$chrome" ]]; then
  for c in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" "$(command -v google-chrome || true)" "$(command -v chromium || true)" "$(command -v chromium-browser || true)"; do
    if [[ -n "$c" && -x "$c" ]]; then chrome="$c"; break; fi
  done
fi
if [[ -z "$chrome" ]]; then echo "Chrome not found; set CHROME=/path/to/chrome" >&2; exit 1; fi
"$chrome" --headless=new --enable-unsafe-swiftshader --use-angle=swiftshader --hide-scrollbars --no-pdf-header-footer \
  --allow-file-access-from-files --virtual-time-budget=15000 --run-all-compositor-stages-before-draw \
  --print-to-pdf="$out/deck.pdf" "file://$here/index.html?print" 2>/dev/null
echo "Wrote $out/deck.pdf"
