# VANTA Bookmarks Vault

An Obsidian-style vault of the X bookmarks of @thevantajack (user id `2067245975278936064`). The repo is the source of truth; any Drive copy is a snapshot.
Each bookmark is one Markdown file with YAML frontmatter, stored flat in `bookmarks/`. Views are Obsidian Bases (`.base`) files in `bases/`.

Snapshot: 1,401 bookmarks, pulled through 2026-12-08 08:55 (Asia/Manila, UTC+8). Offer statuses were recomputed on 2026-12-08.

## Layout
```
bookmarks/   one file per bookmark, <handle>-<id>.md (lowercase), no subfolders
bases/       Obsidian Bases views (all filtered to the bookmarks/ folder)
data/        bookmarks.json (full records + "tco" t.co expansion map), offers_live.json (hand-checked offer deadlines)
scripts/     export_vault.py, validate_vault.py, and the X pull/analysis scripts from the original index
```

## Frontmatter schema
Exactly these keys, nothing else.

| key | type | notes |
|---|---|---|
| `id` | string | post id, always quoted |
| `url` | string | post URL |
| `author_handle` | string | `"@handle"` (no display-name field) |
| `topics` | list | cluster names: primary first, then secondary clusters |
| `date_posted` | date | `YYYY-MM-DD`, UTC date of the post |
| `date_saved` | date | only when known: bookmarks first captured by daily runs after the initial pull on 2026-11-29 (X does not expose when a bookmark was saved). Absent for the initial 1,068 |
| `links` | list | expanded outbound URLs (may be `[]`) |
| `type` | `post` / `long-post` / `article` | |
| `quoted_url` | string | only if the post quotes another post |
| `quoted_author_handle` | string | only if the quoted post could be fetched |
| `time_sensitive` | boolean | classifier flag for offers/promos/deadlines |
| `deadline` | date | only when a date is stated in the post or its quote. With several dates: the nearest one not yet passed, else the latest. Dates are as stated in the posts and unverified |
| `offer_status` | `live` / `expired` | only when `time_sensitive` is true. `expired` = deadline before today; `live` = deadline today or later, or no deadline stated |

Body: `# @handle — date`, post link, full post text (t.co links expanded), `## Quoted post` (blockquote of the quoted post, or a note on why it could not be fetched), and `## Article` for X articles.

Topics (12): Free AI credits & promos; Muse skills & workflows; Coding agents, skills & dev tools; UI, design & motion; Model releases & AI news; Agent platforms: Grok Bot, Hermes, Gemini agents; AI image & video generation; Apps, devices & utilities; Earning & side income; Prompts, guides & AI usage tips; Account access, resale & anti-ban workarounds; Other / misc. Classification is rule-based (`scripts/analyze.py`) and reviewed by hand.

## Site (GitHub Pages)
Live: https://vanta-jack.github.io/x-bookmarks/

A static search frontend (plain HTML/CSS/JS in `site/`; vendored MiniSearch, marked, DOMPurify) that reads the vault's YAML frontmatter.
- `scripts/build_site.py` parses every `bookmarks/*.md` (PyYAML frontmatter + body) into `site/data/bookmarks.json` (git-ignored, generated).
- `.github/workflows/pages.yml` runs that build on every push that touches `bookmarks/`, `site/` or the script, then deploys `site/` with `actions/upload-pages-artifact` + `actions/deploy-pages`. Editing a bookmark file therefore updates the site.
- Features: full-text search (body, handle, topics, links, quoted post), filters (topics, type, time-sensitive / live / expired, has quote, `date_posted` range), sort by `date_posted` or `deadline`, detail view with the raw frontmatter table and rendered body, and a linkable URL hash (`#q=credits&offer=live`). The footer shows the commit and build time.
- Local run: `pip install pyyaml && python scripts/build_site.py && python -m http.server -d site`.
- `scripts/shoot.py <url> <dir>` captures the screenshots with Playwright.

## Open in Obsidian
Open this folder as a vault (Obsidian 1.9+ for Bases). Open any file in `bases/`:
- `All bookmarks.base`: every bookmark, newest posted first
- `Live offers.base`: `time_sensitive` and `offer_status` live, soonest deadline first (no-deadline items sort last)
- `Expired offers.base`
- `By topic.base`: one view grouped by primary topic, plus one view per topic
- `Recently saved.base`: bookmarks with a `date_saved`, newest first

## Refresh (any agent)
1. Pull bookmarks with the X API `GET /2/users/2067245975278936064/bookmarks` (`max_results` 25 per page, follow `next_token`). Request `tweet.fields` `note_tweet,article,created_at,entities,public_metrics,lang,referenced_tweets,attachments`; `expansions` `author_id,referenced_tweets.id`; `user.fields` `username,name`. The referenced/quoted post field is required: it is the only source of quote links.
2. Depth-1 quote crawl: fetch every post with a `quoted` reference through `GET /2/tweets?ids=` (batches of 100, same fields; the response omits `referenced_tweets`, so quote links come from step 1). Failures (protected, deleted) are stored with a reason. Quotes of quotes are not crawled. `scripts/quotes.py` and `scripts/refresh.sh` implement steps 1–2 bookkeeping and the analysis (`merge.py`, `analyze.py`); they expect a working directory with `raw/` as described in their docstrings.
3. Update `data/bookmarks.json` (keep `first_seen` for existing ids; set it for new ids) and `data/offers_live.json`; rebuild the `tco` map with `python3 scripts/build_tco_map.py <raw_dir> data/bookmarks.json`.
4. `python3 scripts/export_vault.py` regenerates `bookmarks/*.md` and `bases/*.base` idempotently and recomputes `offer_status` against today (Asia/Manila; override with `--today YYYY-MM-DD`).
5. `python3 scripts/validate_vault.py` (needs PyYAML), then commit.

Rate limits seen: about 30 calls/min and 1,000/day.
