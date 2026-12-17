#!/bin/sh
# Re-run every agent-D test through the harness (t07 takes ~35 s, t09 ~30 s).
S="$(cd "$(dirname "$0")/../.." && pwd)"
for t in "$S"/tests/D/t*.py; do
  echo "######## $(basename "$t")"
  python3 "$S/harness.py" py D "$t"
done
