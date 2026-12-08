#!/usr/bin/env bash
# Concatenate canvas_data/rows_*.txt into one EditCanvas new_string file (rows + marker).
cd "$(dirname "$0")/canvas_data" && for f in rows_*.txt; do cat "$f"; [ -n "$(tail -c1 "$f")" ] && echo; done > ../rows_payload.txt && echo "/*ROWS_END*/" >> ../rows_payload.txt && echo "wrote rows_payload.txt"
