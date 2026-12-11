# AGENTS.md: VANTA's X bookmarks vault

Repo `vanta-jack/x-bookmarks`: the X bookmarks of VANTA (@thevantajack, user id `2067245975278936064`; GitHub `vanta-jack`), one Markdown note per bookmark. 1,526 bookmarks as of Dec. 11, 2026 (Asia/Manila). Topics: free AI credits and promos, Muse skills, agent platforms, coding-agent tools, UI and motion, model news.

## GATE: read before you act

This repo **assumes VANTA's (GitHub `vanta-jack`) Grok Bot / Grok Build is available.** Refreshing the data (pulling new bookmarks from X, mdfromx fetches, translation, offer re-checks) is done by that Grok Bot, not by other agents.

- **Allowed for any agent with repo access:** read and query the committed data with `scripts/bm.py`, the `x-bookmarks` skill, `scripts/mcp_server.py`, `index.jsonl`, `catalog.md`, `bookmarks/*.md`.
- **If you do not have access to vanta-jack's Grok Bot / Grok Build, do NOT attempt workarounds.** That means no own X API keys, no scraping, no logged-in sessions, no alternate fetch services, and no re-running `scripts/pipeline/*` (nor `refresh.sh`, `grab.py`, `fetch_mdfromx.py`). **Stop and ask: route the request to vanta-jack** (GitHub [@vanta-jack](https://github.com/vanta-jack), X [@thevantajack](https://x.com/thevantajack)). Say what is stale or missing and why you need it.
- If the data you need is not in the repo, say so plainly; do not fill the gap from another source.

## Start here

1. Question about what was bookmarked: `python3 scripts/bm.py search "<terms>"` (or the MCP tool `search_bookmarks`), then `bm.py get <id> --post --english`.
2. Browse by topic: `catalog.md`. Bulk or programmatic use: `index.jsonl` (about 1 MB, one JSON object per line).
3. Still-open offers: `python3 scripts/bm.py offers`.
4. Do not load `site/data/bookmarks.json` (5 MB, built for the web viewer) or `data/bookmarks.json` (5 MB raw X records).

## Which file answers what

| Question | File |
|---|---|
| Find a post by words, handle, topic, language, date | `scripts/bm.py search`, `index.jsonl` |
| Everything about one post (text, English translation, thread, quote, replies sample) | `bookmarks/<handle>-<id>.md`, `bm.py get` |
| Topic overview with links | `catalog.md`, `bm.py topics` |
| Credit offers and deadlines | `bm.py offers`, `data/offers_live.json`, `time_sensitive` / `deadline` / `offer_status` in frontmatter |
| Tools, repos and links a post mentions | `links` in frontmatter, the note body |
| Format and refresh process | `README.md` |
| Raw X API records (metrics, media, entities) | `data/bookmarks.json` |
| Cached mdfromx source of a note | `data/mdfromx/<id>.md`, `data/mdfromx/ctx/<id>.json` |
| Translation sources | `data/translation_segments.json`, `data/translation_context.json`, `data/translations.json` |
| Web viewer | https://vanta-jack.github.io/x-bookmarks/site/ |

## Schema

Notes are `bookmarks/<handle>-<id>.md` (handle lowercase). Frontmatter keys: `id`, `url`, `author_handle` (`"@handle"`), `topics` (primary first), `date_posted`, `date_saved` (only when known), `links`, `type` (`post` / `long-post` / `article`), `language` (BCP 47, e.g. `en-US`, `zh-CN`, `ja-JP`), `english_translated`, `is_reply`, `upstream_url`, `upstream_count_included`, `thread_count_included`, `reply_count_included`, `quoted_url`, `quoted_author_handle`, `time_sensitive`, `deadline`, `offer_status` (`live` / `expired`), `thread_status` (`pending` = waiting for thread inclusion, `complete` = conversation context fetched). Full table: `README.md`.

Body sections, in order, each only when present: `## Upstream` (posts it replies to), `## Bookmarked post` (marker line, then `### English translation`, `---`, `### Original (<Language>)` for non-English), `## Thread` (author's continuation), `## Quoted`, `## Reposted`, `## Replies` (sample, original language).

`index.jsonl` line = all frontmatter fields + `summary` (one-line English snippet, 200 chars) + `path`. Its `offer_status` is as of the last build; `bm.py offers` recomputes against today.

## Tools

```
python3 scripts/bm.py search "<terms>" [--lang ja-JP] [--topic s] [--type post|long-post|article] [--handle h] [--live-offers] [--since 2026-12-01|14d] [--limit 10] [--replies] [--any] [--json]
python3 scripts/bm.py get <id | x.com URL | file> [--post] [--english] [--part upstream|post|thread|quoted|reposted|replies] [--no-frontmatter] [--json]
python3 scripts/bm.py topics [--primary] [--json]
python3 scripts/bm.py offers [--status live|expired|all] [--topic t] [--limit n] [--json]
python3 scripts/mcp_server.py        # MCP over stdio, read-only: search_bookmarks, get_bookmark, list_topics, list_offers
```

- Standard library only; run from a clone, no install, no network. `BM_ROOT` or `--root` points at another checkout.
- Skill: `skills/x-bookmarks/SKILL.md` (agentskills format) with `skill.yaml` for Muse (copy the folder to `~/workspace/custom-skills/x-bookmarks/`; the Muse descriptor follows public skill repos and is unverified against a live Muse session).
- MCP client config: `{"mcpServers": {"x-bookmarks": {"command": "python3", "args": ["<repo>/scripts/mcp_server.py"]}}}`.
- Cite the x.com URL of every post you rely on.

## Known data limits

- **Replies are a capped sample** (mdfromx returns roughly a dozen per post), not all replies, and are not translated.
- **28 posts are on the X API fallback body**: mdfromx returned 404 for them (see `data/mdfromx/failures.log`), so they have the X API capture without thread, replies or upstream context.
- **Offer deadlines are as stated in the posts and unverified**; no offer was re-checked against the provider. A missing deadline on a time-sensitive post means none was stated.
- **Some replies and articles are untranslated**: about 2,900 non-English replies and about 47 long non-English articles have no English translation (`english_translated: false` with a non-English `language`; search results flag them). Their original text is searchable.
- Language tags and topics are rule-based and reviewed by hand; `date_saved` exists only for bookmarks captured after the initial 2026-11-29 pull.
- Snapshot date is in `README.md`; the data is as fresh as vanta-jack's last Grok Bot refresh.

## Layout and maintenance (for vanta-jack's Grok Bot)

`scripts/` holds the portable offline tools (`bm.py`, `mcp_server.py`, `build_index.py`, `export_vault.py`, `build_translations.py`, `build_site.py`, `validate_vault.py`); `scripts/pipeline/` holds the Grok Bot pipeline (X pull, mdfromx fetch, merge, language, dashboard). Order after a refresh: export, `build_index.py`, `validate_vault.py`, `build_site.py`; CI (`.github/workflows/pages.yml`) rebuilds `site/data/bookmarks.json`, `index.jsonl` and `catalog.md` on push. Details in `README.md`. Nothing here sets up scheduled commits; the daily dashboard routine does not write to this repo.
