---
name: x-bookmarks
description: Search and read VANTA's (@thevantajack) X bookmarks vault (1,400+ bookmarked posts about free AI credits, Muse, agents, dev tools, with English translations, threads, quoted posts and live-offer deadlines) from a clone of vanta-jack/x-bookmarks. Use when asked what VANTA bookmarked, to find a bookmarked post, tool, repo or offer, or which credit offers are still live. Read-only; never refreshes data.
compatibility: Needs python3 (standard library only) and a clone of https://github.com/vanta-jack/x-bookmarks. No network, no API keys.
metadata:
  short-description: Query VANTA's X bookmarks vault (search, get, topics, offers)
  owner: vanta-jack
---

# x-bookmarks

> **GATE: read first.** This vault assumes VANTA's (GitHub `vanta-jack`) **Grok Bot / Grok Build** is available. Refreshing the data (pulling new bookmarks, mdfromx fetches, translations, offer re-checks) is done by that Grok Bot. Querying the committed data with this skill is fine for any agent with repo access. **If you do not have access to vanta-jack's Grok Bot / Grok Build, do NOT work around it:** no own X API keys, scraping, logged-in sessions, alternate fetch services, and do not re-run `scripts/pipeline/*`. Stop and ask / route the request to vanta-jack (GitHub @vanta-jack, X @thevantajack).

Run from the repo root (or set `BM_ROOT`). Standard library only.

```
python3 scripts/bm.py search "<terms>" [--lang ja-JP] [--topic "<substr>"] [--type post|long-post|article] [--handle h]
                                       [--live-offers] [--since 2026-12-01|14d] [--limit 10] [--replies] [--any] [--json]
python3 scripts/bm.py get <tweet-id | x.com URL | file> [--post] [--english] [--part upstream|post|thread|quoted|reposted|replies] [--no-frontmatter] [--json]
python3 scripts/bm.py topics [--primary] [--json]
python3 scripts/bm.py offers [--status live|expired|all] [--topic t] [--limit n] [--json]
```

- `search` returns id, handle, date, topics, one-line English snippet, x.com URL and note path. Terms are ANDed substrings (quote phrases). It covers English translations and original text of the bookmarked post, upstream, thread and quoted posts; `--replies` adds the replies sample.
- `get --post --english` gives just the bookmarked post in English. Use it instead of opening large files or `site/data/bookmarks.json` (5 MB).
- `offers` recomputes live/expired against today's date in Asia/Manila. Deadlines are as stated in the posts and are unverified.
- Cite the x.com URL of every post you rely on.

MCP alternative: `python3 scripts/mcp_server.py` (stdio, read-only; tools `search_bookmarks`, `get_bookmark`, `list_topics`, `list_offers`).

Known limits: replies are a capped sample per post; 28 posts use the X API fallback body instead of mdfromx; offer deadlines are unverified; some replies and articles are untranslated (search results flag these). Full file map and schema: `AGENTS.md`.
