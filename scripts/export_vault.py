#!/usr/bin/env python3
"""Regenerate bookmarks/*.md and bases/*.base from data/bookmarks.json (idempotent).

Usage: python3 scripts/export_vault.py [--today YYYY-MM-DD] [--data data/bookmarks.json] [--offers data/offers_live.json]

- One flat file per bookmark: bookmarks/<handle>-<id>.md (lowercase, sanitized).
- offer_status is recomputed against today's date (Asia/Manila unless --today is given):
  deadline before today = expired, otherwise live. time_sensitive posts with no stated deadline are live.
- deadline: when data/offers_live.json lists the post, its dates are used (hand-checked);
  otherwise deadlines_stated from the record. With several dates the nearest one not yet passed is used,
  or the latest one if all have passed. Month/day dates without a year that fall more than 60 days before the post date roll to the next year.
- date_posted is the UTC calendar date of created_at. date_saved is first_seen's date, only for bookmarks first
  captured after the initial pull (2026-11-29T21:35+08:00); X does not expose the real save time.
- Files in bookmarks/ that no longer correspond to a record are removed.
- Body: the post as Markdown from mdfromx.com (data/mdfromx/<id>.md, fetched by scripts/fetch_mdfromx.py), cleaned of mdfromx
  chrome. If mdfromx returned nothing, the body falls back to the X-API text with a note.
- language (BCP 47, data/languages.json) and english_translated (true when the file carries a complete English translation,
  data/translations.json built by scripts/build_translations.py). When translated, the body shows the English translation
  first, then the original, separated by a rule.
- Display dates in the body use "Dec. 8, 2026" (AP-style month: Jan. Feb. March April May June July Aug. Sept. Oct. Nov. Dec.);
  frontmatter dates stay ISO.
"""
import argparse, glob, hashlib, html, json, os, re, sys
from datetime import date, datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INITIAL_PULL_END = '2026-11-29T21:35:00+08:00'
MONTHS = {m: i + 1 for i, m in enumerate('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split())}

ap = argparse.ArgumentParser()
ap.add_argument('--today'); ap.add_argument('--data', default=os.path.join(ROOT, 'data/bookmarks.json'))
ap.add_argument('--offers', default=os.path.join(ROOT, 'data/offers_live.json'))
a = ap.parse_args()
today = date.fromisoformat(a.today) if a.today else datetime.now(timezone(timedelta(hours=8))).date()

D = json.load(open(a.data)); recs = D['bookmarks']; TCO = D.get('tco', {})
offers = json.load(open(a.offers)).get('items', []) if os.path.exists(a.offers) else []
CLUSTERS = {'credits': 'Free AI credits & promos', 'muse': 'Muse skills & workflows', 'coding': 'Coding agents, skills & dev tools',
            'design': 'UI, design & motion', 'news': 'Model releases & AI news', 'agents': 'Agent platforms: Grok Bot, Hermes, Gemini agents',
            'media': 'AI image & video generation', 'apps': 'Apps, devices & utilities', 'earn': 'Earning & side income',
            'guides': 'Prompts, guides & AI usage tips', 'accounts': 'Account access, resale & anti-ban workarounds', 'other': 'Other / misc'}

LANGS = json.load(open(os.path.join(ROOT, 'data/languages.json'))) if os.path.exists(os.path.join(ROOT, 'data/languages.json')) else {}
TRANS = json.load(open(os.path.join(ROOT, 'data/translations.json'))) if os.path.exists(os.path.join(ROOT, 'data/translations.json')) else {}
FAILS = {}
_fl = os.path.join(mdx.CACHE, 'failures.log')
if os.path.exists(_fl):
    for _l in open(_fl, encoding='utf-8'):
        _p = _l.rstrip('\n').split('\t')
        if len(_p) >= 3: FAILS[_p[1]] = _p[2]
LANG_NAMES = {'en': 'English', 'ja': 'Japanese', 'zh': 'Chinese', 'ko': 'Korean', 'es': 'Spanish', 'pt': 'Portuguese', 'fr': 'French',
              'de': 'German', 'id': 'Indonesian', 'vi': 'Vietnamese', 'th': 'Thai', 'ru': 'Russian', 'ar': 'Arabic', 'hi': 'Hindi',
              'fa': 'Persian', 'tr': 'Turkish', 'ro': 'Romanian', 'tl': 'Filipino'}
AP_MONTHS = ['Jan.', 'Feb.', 'March', 'April', 'May', 'June', 'July', 'Aug.', 'Sept.', 'Oct.', 'Nov.', 'Dec.']
def fmt_date(iso_s):
    y, m, d = (int(x) for x in iso_s[:10].split('-'))
    return f'{AP_MONTHS[m - 1]} {d}, {y}'
def q(s): return json.dumps(s, ensure_ascii=False)
def clean(t):
    t = html.unescape(t or '')
    return re.sub(r'https://t\.co/\w+', lambda m: TCO.get(m.group(0), m.group(0)) or '', t).replace('\r', '').strip()
def sanitize(s): return re.sub(r'[^a-z0-9_-]+', '_', s.lower())
def iso(ts): return ts[:10]

offer_dates = {}
for it in offers:
    m = re.search(r'status/(\d+)', it.get('url', '')); dm = re.match(r'\s*([A-Z][a-z]{2}) (\d{1,2})(?:, (\d{4}))?', it.get('deadline', ''))
    if m and dm and dm.group(1) in MONTHS:
        mo, dd = MONTHS[dm.group(1)], int(dm.group(2))
        yr = int(dm.group(3)) if dm.group(3) else (2027 if mo <= 3 else 2026)
        offer_dates.setdefault(m.group(1), []).append(date(yr, mo, dd))

def deadline_for(b):
    if b['id'] in offer_dates: c = offer_dates[b['id']]
    else:
        c = []
        posted = date.fromisoformat(iso(b['created_at']))
        for x in b.get('deadlines_stated', []):
            d = date.fromisoformat(x['date'])
            if not re.search(r'20\d\d', x.get('phrase', '')) and (posted - d).days > 60: d = d.replace(year=d.year + 1)
            c.append(d)
    if not c: return None
    up = [d for d in c if d >= today]
    return min(up) if up else max(c)

def topics_for(b):
    t = [b.get('cluster_name') or CLUSTERS.get(b.get('cluster'), 'Other / misc')]
    for k in b.get('secondary_tags', []):
        n = CLUSTERS.get(k)
        if n and n not in t: t.append(n)
    return t

def bq(t): return '\n'.join('> ' + l if l else '>' for l in t.split('\n'))

def sha1(t): return hashlib.sha1(t.encode()).hexdigest()

import build_translations as _bt
def fallback_body(b): return _bt.xapi_body(b)

def render(b):
    h = b['author_handle']; ts = bool(b.get('time_sensitive'))
    typ = 'article' if (b.get('article_title') or b.get('article_body')) else ('long-post' if b.get('is_long_post') else 'post')
    links = []
    for u in b.get('expanded_links', []):
        if u and u not in links: links.append(u)
    fm = ['---', f'id: {q(b["id"])}', f'url: {q(b["url"])}', f'author_handle: {q("@" + h)}', 'topics:']
    fm += [f'  - {q(t)}' for t in topics_for(b)]
    fm.append(f'date_posted: {iso(b["created_at"])}')
    if b.get('first_seen') and datetime.fromisoformat(b['first_seen']) > datetime.fromisoformat(INITIAL_PULL_END):
        fm.append(f'date_saved: {iso(b["first_seen"])}')
    fm += ['links:' if links else 'links: []'] + [f'  - {q(u)}' for u in links]
    fm.append(f'type: {typ}')
    notes = []
    raw = mdx.load_raw(b['id'])
    content = mdx.clean_mdfromx(raw) if raw else ''
    if not content:
        why = FAILS.get(b['id'], 'no cached response')
        why = re.sub(r'\s+', ' ', why); m = re.search(r'"detail":\s*"([^"]+)"', why)
        why = (re.match(r'HTTP \d+', why).group(0) + (f': {m.group(1)}' if m else '')) if re.match(r'HTTP \d+', why) else why[:80]
        notes.append(f'> Note: mdfromx.com returned no content for this post ({why}). The text below is the X API capture.')
        content = fallback_body(b)
    tr = TRANS.get(b['id'])
    if tr and tr.get('src_sha') != sha1(content): tr = None  # stale cache for this content
    translated = bool(tr and tr.get('complete'))
    li = LANGS.get(b['id'], {}); lang = li.get('language') or 'und'
    fm.append(f'language: {lang}')
    fm.append(f'english_translated: {"true" if translated else "false"}')
    qd = b.get('quoted')
    if qd:
        fm.append(f'quoted_url: {q(qd["url"])}')
        if qd.get('fetched') and qd.get('author_handle'): fm.append(f'quoted_author_handle: {q("@" + qd["author_handle"])}')
    fm.append(f'time_sensitive: {"true" if ts else "false"}')
    if ts:
        dl = deadline_for(b)
        if dl: fm.append(f'deadline: {dl.isoformat()}')
        fm.append(f'offer_status: {"expired" if dl and dl < today else "live"}')
    fm.append('---')
    body = [f'# @{h} — {fmt_date(b["created_at"])}', '', f'[Post on X]({b["url"]})', '']
    if notes: body += notes + ['']
    if translated:
        lname = LANG_NAMES.get(lang.split('-')[0], lang)
        orig_label = f'Original ({lname})' if lang != 'en-US' else 'Original (English; quoted post in another language)'
        body += ['## English translation', '', mdx.demote(tr['en'], 2), '', '---', '', f'## {orig_label}', '', mdx.demote(content, 2)]
    else:
        if lang not in ('en-US', 'und') or (tr and not tr.get('complete')):
            body += ['> English translation not yet available for this post.', '']
        body.append(mdx.demote(content, 1))
    return f'{h.lower()}-{b["id"]}', '\n'.join(fm) + '\n\n' + '\n'.join(body) + '\n'

out = os.path.join(ROOT, 'bookmarks'); os.makedirs(out, exist_ok=True)
names = set()
for b in recs:
    base, text = render(b)
    fn = sanitize(base) + '.md'
    if fn in names: sys.exit('duplicate filename ' + fn)
    names.add(fn)
    p = os.path.join(out, fn)
    if not os.path.exists(p) or open(p, encoding='utf-8').read() != text: open(p, 'w', encoding='utf-8').write(text)
for p in glob.glob(os.path.join(out, '*.md')):
    if os.path.basename(p) not in names: os.remove(p)

# ---- Obsidian Bases ----
COLS = ['file.name', 'author_handle', 'topics', 'date_posted', 'date_saved', 'type', 'language', 'english_translated', 'time_sensitive', 'deadline', 'offer_status', 'quoted_author_handle', 'url']
PROPS = {'file.name': 'Post', 'author_handle': 'Author', 'topics': 'Topics', 'date_posted': 'Posted', 'date_saved': 'Saved', 'type': 'Type', 'language': 'Language', 'english_translated': 'English translated',
         'time_sensitive': 'Time-sensitive', 'deadline': 'Deadline', 'offer_status': 'Offer status', 'quoted_author_handle': 'Quotes', 'url': 'Link'}
def base(views, extra_filters=None):
    L = ['filters:', '  and:', '    - file.inFolder("bookmarks")'] + [f'    - {x}' for x in (extra_filters or [])]
    L += ['properties:'] + [f'  {k}:\n    displayName: {q(v)}' for k, v in PROPS.items()] + ['views:']
    for name, vf, sort, group in views:
        L += [f'  - type: table', f'    name: {q(name)}']
        if vf: L += ['    filters:', '      and:'] + [f'        - {q(x)}' for x in vf]
        if group: L += ['    groupBy:', f'      property: {group}', '      direction: ASC']
        L += ['    order:'] + [f'      - {c}' for c in COLS]
        L += ['    sort:'] + [f'      - property: {p}\n        direction: {d}' for p, d in sort]
    return '\n'.join(L) + '\n'
POSTED = [('date_posted', 'DESC')]
bd = os.path.join(ROOT, 'bases'); os.makedirs(bd, exist_ok=True)
topics = sorted({t for b in recs for t in topics_for(b)})
files = {
 'All bookmarks.base': base([('All bookmarks', None, POSTED, None), ('Translated', ['english_translated == true'], POSTED, None)]),
 'Live offers.base': base([('Live offers', ['time_sensitive == true', 'offer_status == "live"'], [('deadline', 'ASC')], None)]),
 'Expired offers.base': base([('Expired offers', ['time_sensitive == true', 'offer_status == "expired"'], [('deadline', 'DESC')], None)]),
 'Recently saved.base': base([('Recently saved', ['date_saved'], [('date_saved', 'DESC'), ('date_posted', 'DESC')], None)]),
 'By topic.base': base([('Grouped by primary topic', None, POSTED, 'formula.primary_topic')] +
                      [(t, [f'topics.contains({q(t)})'], POSTED, None) for t in topics]),
}
files['By topic.base'] = files['By topic.base'].replace('properties:', 'formulas:\n  primary_topic: topics[0]\nproperties:', 1)
for old in glob.glob(os.path.join(bd, '*.base')): os.remove(old)
for k, v in files.items(): open(os.path.join(bd, k), 'w', encoding='utf-8').write(v)

live = exp = 0
for b in recs:
    if b.get('time_sensitive'):
        dl = deadline_for(b)
        if dl and dl < today: exp += 1
        else: live += 1
print(f'{len(names)} files; as of {today}: time-sensitive live {live}, expired {exp}; {len(files)} base files')
