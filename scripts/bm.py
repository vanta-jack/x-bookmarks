#!/usr/bin/env python3
"""bm.py: query CLI for the x-bookmarks vault (VANTA / @thevantajack). Pure Python standard library, read-only.

Run it from a fresh clone, no install and no network:

  python3 scripts/bm.py search "x-post-reader" --limit 5
  python3 scripts/bm.py search Muse --lang ja-JP --topic "Muse skills" --since 14d --json
  python3 scripts/bm.py search "free credits" --live-offers
  python3 scripts/bm.py get 2129546410408440213            # frontmatter + whole body
  python3 scripts/bm.py get https://x.com/taki_auto/status/2129546410408440213 --post --english
  python3 scripts/bm.py topics [--primary]
  python3 scripts/bm.py offers [--status live|expired|all]

Results are compact (id, handle, date, topics, one-line English snippet, x.com URL) so an agent never has to load
site/data/bookmarks.json. Search covers the English translations and the original text (bookmarked post, upstream,
thread, quoted post; add --replies to include the replies sample).

GATE: the committed data assumes VANTA's (GitHub vanta-jack) Grok Bot / Grok Build refreshes it. This tool only READS the
committed files, which is fine for any agent with repo access. If the data looks stale or something is missing, do NOT
work around it (no own X API keys, scraping, logged-in sessions, alternate fetch services, or re-running scripts/pipeline/*).
Stop and route the request to vanta-jack (GitHub @vanta-jack, X @thevantajack). See AGENTS.md.
"""
import argparse
import json
import os
import re
import shlex
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(os.environ.get('BM_ROOT') or Path(__file__).resolve().parents[1])
MANILA = timezone(timedelta(hours=8))
SECTION_ORDER = ['upstream', 'post', 'thread', 'quoted', 'reposted', 'replies']
SECTION_TITLES = {'upstream': 'Upstream', 'post': 'Bookmarked post', 'thread': 'Thread', 'quoted': 'Quoted',
                  'reposted': 'Reposted', 'replies': 'Replies'}
_TITLE_TO_KEY = {v.lower(): k for k, v in SECTION_TITLES.items()}


# ----------------------------------------------------------------------------- files
def parse_file(text):
    """Split a vault note into (frontmatter dict, body). Handles exactly the YAML this vault writes (scalars, JSON-quoted
    strings, ISO dates, booleans, integers, lists of quoted strings)."""
    if not text.startswith('---\n'):
        return {}, text
    end = text.index('\n---\n', 4)
    fm, key = {}, None
    for line in text[4:end].split('\n'):
        if line.startswith('  - ') and key is not None:
            fm[key].append(_scalar(line[4:]))
            continue
        m = re.match(r'^([A-Za-z_]+):\s*(.*)$', line)
        if not m:
            continue
        key, val = m.group(1), m.group(2)
        if val == '':
            fm[key] = []
        elif val == '[]':
            fm[key] = []
            key = None
        else:
            fm[key] = _scalar(val)
            key = None
    return fm, text[end + 5:].lstrip('\n')


def _scalar(v):
    v = v.strip()
    if v.startswith('"'):
        return json.loads(v)
    if v in ('true', 'false'):
        return v == 'true'
    if re.fullmatch(r'-?\d+', v):
        return int(v)
    return v


def split_sections(body):
    """Body -> {key: text} for the H2 sections (upstream, post, thread, quoted, reposted, replies); '' = text before the first one."""
    out, cur, buf = {}, '', []
    for line in body.split('\n'):
        m = re.match(r'^## (.+?)\s*$', line)
        if m and m.group(1).lower() in _TITLE_TO_KEY:
            out[cur] = '\n'.join(buf).strip('\n')
            cur, buf = _TITLE_TO_KEY[m.group(1).lower()], []
        else:
            buf.append(line)
    out[cur] = '\n'.join(buf).strip('\n')
    return out


def post_parts(section_text):
    """Bookmarked post section -> (english, original). english == original text when the post is already English."""
    t = re.sub(r'^> (This is the post that was bookmarked|English translation not yet available).*\n?', '', section_text or '', flags=re.M).strip()
    m = re.search(r'^### English translation\s*$', t, flags=re.M)
    if not m:
        return t, t
    rest = t[m.end():]
    o = re.search(r'^### Original \(.*?\)\s*$', rest, flags=re.M)
    if not o:
        return rest.strip(), rest.strip()
    en = re.sub(r'\n---\s*$', '', rest[:o.start()].rstrip()).strip()
    return en, rest[o.end():].strip()


def strip_markdown(t):
    t = re.sub(r'^>.*$', '', t, flags=re.M)  # quoted / media blocks
    t = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', t)
    t = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', t)
    t = re.sub(r'https?://\S+', '', t)
    t = re.sub(r'^#{1,6}\s*', '', t, flags=re.M)
    t = re.sub(r'[*_`]{1,3}', '', t)
    return re.sub(r'\s+', ' ', t).strip()


def snippet(text, n=200):
    t = strip_markdown(text)
    if len(t) <= n:
        return t
    cut = t[:n].rsplit(' ', 1)[0] if ' ' in t[:n][-30:] else t[:n]
    return cut.rstrip(' ,;:.-') + '…'


def note_files(root=None):
    return sorted(((root or ROOT) / 'bookmarks').glob('*.md'))


def load_note(path):
    fm, body = parse_file(Path(path).read_text(encoding='utf-8'))
    return fm, body


def lead_snippet(fm, body, n=200):
    """One-line English lead of a bookmark: the English text of the bookmarked post, else the quoted post, else a media/article note."""
    sec = split_sections(body)
    en, _ = post_parts(sec.get('post', ''))
    s = snippet(en, n)
    if not s and sec.get('quoted'):
        s = 'Quote: ' + snippet(sec['quoted'].replace('> ', ''), n - 7)
    if not s:
        s = '(media only)' if '![' in body or '[video]' in body else '(no text)'
    return s


# ----------------------------------------------------------------------------- index
def load_index(root=None):
    """Records from index.jsonl; built in memory from the notes when the file is missing."""
    root = root or ROOT
    p = root / 'index.jsonl'
    if p.exists():
        return [json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]
    recs = []
    for f in note_files(root):
        fm, body = load_note(f)
        r = dict(fm)
        r['path'] = f'bookmarks/{f.name}'
        r['summary'] = lead_snippet(fm, body)
        recs.append(r)
    recs.sort(key=lambda r: (r.get('date_posted', ''), r['id']), reverse=True)
    return recs


def today(override=None):
    return date.fromisoformat(override) if override else datetime.now(MANILA).date()


def effective_status(r, now):
    """live / expired for a time-sensitive record, recomputed against `now`; deadlines are as stated in the posts, unverified."""
    if not r.get('time_sensitive'):
        return None
    dl = r.get('deadline')
    if dl:
        return 'expired' if date.fromisoformat(str(dl)) < now else 'live'
    return r.get('offer_status') or 'live'


def compact(r, now, score=None, match=None):
    handle = r['author_handle'].lstrip('@')
    o = {'id': r['id'], 'handle': '@' + handle, 'date': str(r.get('date_posted')), 'topics': r.get('topics', []),
         'language': r.get('language'), 'english_translated': bool(r.get('english_translated')), 'snippet': r.get('summary', ''), 'url': r.get('url') or f'https://x.com/{handle}/status/{r["id"]}',
         'path': r.get('path')}
    if r.get('time_sensitive'):
        o['offer_status'] = effective_status(r, now)
        o['deadline'] = r.get('deadline')
    if score is not None:
        o['score'] = round(score, 2)
    if match:
        o['matched_in'] = match
    return o


def _since(v):
    if not v:
        return None
    m = re.fullmatch(r'(\d+)d', v)
    if m:
        return today() - timedelta(days=int(m.group(1)))
    return date.fromisoformat(v)


def _filter(recs, lang=None, topic=None, type_=None, live=False, since=None, handle=None, now=None):
    since = _since(since) if isinstance(since, str) else since
    now = now or today()
    out = []
    for r in recs:
        if lang and not str(r.get('language', '')).lower().startswith(lang.lower()):
            continue
        if topic and not any(topic.lower() in t.lower() for t in r.get('topics', [])):
            continue
        if type_ and r.get('type') != type_:
            continue
        if live and effective_status(r, now) != 'live':
            continue
        if since and date.fromisoformat(str(r.get('date_posted'))) < since:
            continue
        if handle and r['author_handle'].lstrip('@').lower() != handle.lstrip('@').lower():
            continue
        out.append(r)
    return out


def split_query(q):
    try:
        return [t for t in shlex.split(q) if t]
    except ValueError:
        return q.split()


def search(query, lang=None, topic=None, type_=None, live_offers=False, since=None, handle=None, limit=10,
           replies=False, any_term=False, root=None, now=None):
    """Substring search (case-insensitive, AND over terms unless any_term) over handle, topics, English snippet and the note
    text (English translation + original of the bookmarked post, upstream, thread, quoted; replies only when asked)."""
    root = root or ROOT
    now = now or today()
    terms = [t.lower() for t in split_query(query or '')]
    recs = _filter(load_index(root), lang, topic, type_, live_offers, since, handle, now)
    hits = []
    for r in recs:
        if not terms:
            hits.append((0.0, r, None))
            continue
        p = root / r['path']
        fm_text = ' '.join([r['author_handle'], ' '.join(r.get('topics', [])), r.get('summary', '')]).lower()
        sec = split_sections(load_note(p)[1]) if p.exists() else {}
        en, orig = post_parts(sec.get('post', ''))
        zones = {'post': (en + '\n' + orig).lower(),
                 'context': '\n'.join(sec.get(k, '') for k in ('upstream', 'thread', 'quoted', 'reposted')).lower()}
        if replies:
            zones['replies'] = sec.get('replies', '').lower()
        score, found, where = 0.0, 0, set()
        for t in terms:
            s = 0.0
            if t in r['author_handle'].lower():
                s += 5; where.add('handle')
            if any(t in x.lower() for x in r.get('topics', [])):
                s += 3; where.add('topics')
            if t in r.get('summary', '').lower():
                s += 3; where.add('snippet')
            for z, w in (('post', 2.0), ('context', 1.0), ('replies', 0.5)):
                if z in zones:
                    c = zones[z].count(t)
                    if c:
                        s += w * min(c, 5); where.add(z)
            if s:
                found += 1
                score += s
        if (found == len(terms)) if not any_term else found:
            hits.append((score, r, sorted(where)))
    hits.sort(key=lambda h: (-h[0], str(h[1].get('date_posted')), h[1]['id']), reverse=False)
    hits.sort(key=lambda h: (-h[0], _neg(h[1].get('date_posted')), h[1]['id']))
    total = len(hits)
    out = [compact(r, now, s if terms else None, w) for s, r, w in hits[:limit]]
    return {'total': total, 'shown': len(out), 'results': out}


def _neg(d):
    return -date.fromisoformat(str(d)).toordinal()


def resolve(ref, root=None):
    root = root or ROOT
    m = re.search(r'/status/(\d+)', ref) or re.fullmatch(r'(\d{8,})', ref.strip())
    if m:
        pid = m.group(1)
        for p in note_files(root):
            if p.name.endswith(f'-{pid}.md'):
                return p
        return None
    p = root / ref
    if p.exists():
        return p
    p = root / 'bookmarks' / (ref if ref.endswith('.md') else ref + '.md')
    return p if p.exists() else None


def drop_originals(text):
    """Remove the '--- / ### Original (...)' blocks that follow an English translation (keeps only the English)."""
    out, skip, lvl = [], False, None
    for line in text.split('\n'):
        m = re.match(r'^(#{2,4}) (.*)$', line)
        if skip:
            if m and len(m.group(1)) <= lvl and not m.group(2).startswith('Original ('):
                skip = False
            else:
                continue
        if m and m.group(2).startswith('Original ('):
            skip, lvl = True, len(m.group(1))
            while out and out[-1].strip() in ('', '---'):
                out.pop()
            continue
        out.append(line)
    return '\n'.join(out)


def get(ref, parts=None, english=False, frontmatter=True, root=None):
    """Return {'path','frontmatter','body'} for an id / x.com URL / file name. `parts` limits the sections
    (upstream, post, thread, quoted, reposted, replies); `english` drops the original-language blocks that follow a translation."""
    p = resolve(ref, root)
    if p is None:
        raise KeyError(f'no bookmark for {ref!r}')
    fm, body = load_note(p)
    sec = split_sections(body)
    head = sec.get('', '')
    keep = [k for k in SECTION_ORDER if k in sec and (not parts or k in parts)]
    chunks = ([head] if not parts or 'head' in parts else [])
    for k in keep:
        chunks.append(f'## {SECTION_TITLES[k]}\n\n{sec[k]}')
    text = '\n\n'.join(c for c in chunks if c.strip())
    if english:
        text = drop_originals(text)
    return {'path': str(p.relative_to(root or ROOT)), 'frontmatter': fm if frontmatter else None, 'body': text.strip() + '\n'}


def topics(primary=False, root=None, now=None):
    now = now or today()
    c, live = {}, {}
    for r in load_index(root):
        ts = r.get('topics', [])[:1] if primary else r.get('topics', [])
        for t in ts:
            c[t] = c.get(t, 0) + 1
            if effective_status(r, now) == 'live':
                live[t] = live.get(t, 0) + 1
    rows = [{'topic': t, 'count': n, 'live_offers': live.get(t, 0)} for t, n in c.items()]
    rows.sort(key=lambda x: (-x['count'], x['topic']))
    return {'basis': 'primary topic' if primary else 'any topic tag', 'total_bookmarks': len(load_index(root)), 'topics': rows}


def offers(status='live', topic=None, limit=0, root=None, now=None):
    """Time-sensitive bookmarks. Status is recomputed against today (Asia/Manila); deadlines are as stated in the posts, unverified."""
    now = now or today()
    rows = []
    for r in _filter(load_index(root), topic=topic):
        st = effective_status(r, now)
        if st is None or (status != 'all' and st != status):
            continue
        rows.append(r)
    far = date.max
    key = lambda r: (r.get('deadline') is None, date.fromisoformat(str(r['deadline'])) if r.get('deadline') else far)
    rows.sort(key=key, reverse=False)
    if status == 'expired':
        rows.sort(key=lambda r: (r.get('deadline') is None, -(date.fromisoformat(str(r['deadline'])).toordinal() if r.get('deadline') else 0)))
    res = [compact(r, now) for r in (rows[:limit] if limit else rows)]
    return {'as_of': now.isoformat(), 'status': status, 'total': len(rows), 'note': 'Deadlines are as stated in the posts and are unverified.', 'results': res}


# ----------------------------------------------------------------------------- CLI
def _print_results(res):
    for i, o in enumerate(res, 1):
        extra = ''
        if o.get('offer_status'):
            extra = f'  [{o["offer_status"]}' + (f' · deadline {o["deadline"]}' if o.get('deadline') else ' · no deadline stated') + ']'
        lang = '' if str(o.get('language', 'en')).startswith('en') or o.get('english_translated') else f'  ({o["language"]}, no English translation yet)'
        print(f'{i}. {o["id"]}  {o["handle"]}  {o["date"]}  [{"; ".join(o["topics"])}]{extra}{lang}')
        print(f'   {o["snippet"]}')
        print(f'   {o["url"]}')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='bm.py', description=__doc__.split('\n\n')[0], epilog='Read-only. See AGENTS.md for the gate.')
    ap.add_argument('--root', help='vault root (default: the repo this script lives in, or $BM_ROOT)')
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('search', help='search bookmarks (English translations + original text)')
    s.add_argument('query', nargs='?', default='', help='terms, ANDed; quote phrases: "free credits" Muse')
    s.add_argument('--lang', help='language tag or prefix, e.g. ja-JP, ja, zh-CN')
    s.add_argument('--topic', help='topic substring, e.g. "free ai credits"')
    s.add_argument('--type', dest='type_', choices=['post', 'long-post', 'article'])
    s.add_argument('--handle', help='author handle')
    s.add_argument('--live-offers', action='store_true', help='only time-sensitive posts that are still live')
    s.add_argument('--since', help='YYYY-MM-DD or Nd (e.g. 14d), by date posted')
    s.add_argument('--limit', type=int, default=10)
    s.add_argument('--replies', action='store_true', help='also search the replies sample')
    s.add_argument('--any', dest='any_term', action='store_true', help='match any term instead of all')
    s.add_argument('--json', action='store_true')
    g = sub.add_parser('get', help='show one bookmark by id, x.com URL or file name')
    g.add_argument('ref')
    g.add_argument('--post', action='store_true', help='only the bookmarked post (translation first, then original)')
    g.add_argument('--english', action='store_true', help='drop original-language blocks that follow an English translation')
    g.add_argument('--part', action='append', choices=SECTION_ORDER, help='only these sections (repeatable)')
    g.add_argument('--no-frontmatter', action='store_true')
    g.add_argument('--json', action='store_true')
    t = sub.add_parser('topics', help='topic counts')
    t.add_argument('--primary', action='store_true', help='count only each bookmark\'s primary (first) topic')
    t.add_argument('--json', action='store_true')
    o = sub.add_parser('offers', help='time-sensitive bookmarks with deadlines')
    o.add_argument('--status', choices=['live', 'expired', 'all'], default='live')
    o.add_argument('--topic')
    o.add_argument('--limit', type=int, default=0)
    o.add_argument('--today', help='override today (YYYY-MM-DD)')
    o.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    global ROOT
    if a.root:
        ROOT = Path(a.root).resolve()
    if not (ROOT / 'bookmarks').is_dir():
        sys.exit(f'bm.py: {ROOT} has no bookmarks/ directory (run it from a clone of vanta-jack/x-bookmarks)')
    if a.cmd == 'search':
        r = search(a.query, a.lang, a.topic, a.type_, a.live_offers, a.since, a.handle, a.limit, a.replies, a.any_term)
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            print(f'{r["total"]} match(es), showing {r["shown"]}')
            _print_results(r['results'])
    elif a.cmd == 'get':
        parts = a.part or (['post'] if a.post else None)
        try:
            r = get(a.ref, parts, a.english, not a.no_frontmatter)
        except KeyError as e:
            sys.exit(f'bm.py: {e.args[0]}')
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            if r['frontmatter']:
                print('---')
                for k, v in r['frontmatter'].items():
                    print(f'{k}: {json.dumps(v, ensure_ascii=False)}' if not isinstance(v, bool) else f'{k}: {str(v).lower()}')
                print('---\n')
            print(r['body'], end='')
    elif a.cmd == 'topics':
        r = topics(a.primary)
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            print(f'{r["total_bookmarks"]} bookmarks · counts by {r["basis"]}')
            for x in r['topics']:
                print(f'{x["count"]:5d}  ({x["live_offers"]} live)  {x["topic"]}')
    elif a.cmd == 'offers':
        r = offers(a.status, a.topic, a.limit, now=today(a.today))
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            print(f'{r["total"]} {a.status} offer(s) as of {r["as_of"]}. {r["note"]}')
            _print_results(r['results'])


if __name__ == '__main__':
    main()
