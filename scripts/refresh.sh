#!/usr/bin/env bash
# Offline part of a refresh. Pull bookmark pages first (README step 1), then run this in two passes:
#   ./refresh.sh quotes   -> merge pages, list quoted ids still to fetch (depth 1)
#   (fetch each printed batch with x get_posts_by_ids, `python3 grab.py qN`, then `python3 quotes.py ingest raw/qN.json`)
#   ./refresh.sh          -> analyze + canvas data
set -e; cd "$(dirname "$0")"
python3 merge.py
if [ "$1" = "quotes" ]; then python3 quotes.py todo; exit 0; fi
python3 quotes.py todo | head -1     # should print "0 to fetch"
python3 analyze.py            # bookmarks.json (uses raw/quoted.json; keeps first_seen)
python3 build_canvas_data.py  # analysis.json + canvas_data/ (new = not in state.known_ids; flag 4 = changed by quote)
bash rows_payload.sh
echo "Now: update offers_live.json, EditCanvas the Page, then python3 update_state.py"
