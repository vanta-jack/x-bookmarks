#!/usr/bin/env python3
"""Regenerate index.jsonl and catalog.md from bookmarks/*.md (offline, deterministic, standard library only).

  index.jsonl  one JSON object per bookmark: all frontmatter fields + `summary` (one-line English snippet) + `path`.
  catalog.md   compact list grouped by primary topic, newest first, with x.com and note links.

Run after export_vault.py (build_site.py calls it too). validate_vault.py checks both files are current.
Offline only: reads the committed notes, never touches X. The Grok Bot pipeline (scripts/pipeline/) is what refreshes the notes;
agents without access to vanta-jack's Grok Bot / Grok Build must not try to refresh the data (see AGENTS.md).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SUMMARY_LEN = 200
CATALOG_LEN = 110


def records(root=ROOT):
    recs = []
    for f in bm.note_files(root):
        fm, body = bm.load_note(f)
        r = dict(fm)
        r['path'] = f'bookmarks/{f.name}'
        r['summary'] = bm.lead_snippet(fm, body, SUMMARY_LEN)
        recs.append(r)
    recs.sort(key=lambda r: (str(r.get('date_posted', '')), r['id']), reverse=True)
    return recs


def index_text(recs):
    return ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in recs)


def catalog_text(recs):
    groups = {}
    for r in recs:
        groups.setdefault((r.get('topics') or ['Uncategorized'])[0], []).append(r)
    out = ['# Catalog of VANTA\'s X bookmarks', '',
           f'{len(recs)} bookmarks, grouped by primary topic (a bookmark can carry more topics; see the note or index.jsonl), newest first. '
           'Each line: [@handle, date posted](x.com link), English snippet, [note](file). ⏰ = time-sensitive, deadline as stated in the post (unverified). '
           'Untranslated non-English posts show their original text and a language tag.', '']
    out.append('Topics: ' + ' · '.join(f'[{t}](#{_anchor(t)}) ({len(v)})' for t, v in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))))
    out.append('')
    for t, v in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        out += [f'## {t} ({len(v)})', '']
        for r in v:
            h = r['author_handle']
            url = r.get('url') or f'https://x.com/{h.lstrip("@")}/status/{r["id"]}'
            sn = bm.snippet(r['summary'], CATALOG_LEN)
            tag = ''
            if not str(r.get('language', 'en')).startswith('en') and not r.get('english_translated'):
                tag = f' ({r["language"]}, untranslated)'
            ts = ''
            if r.get('time_sensitive'):
                ts = f' ⏰ {r["deadline"]}' if r.get('deadline') else ' ⏰'
            out.append(f'- [{h}, {r["date_posted"]}]({url}) {sn}{tag}{ts} · [note]({r["path"].replace(" ", "%20")})')
        out.append('')
    return '\n'.join(out)


def _anchor(t):
    import re
    return re.sub(r'[^\w\- ]', '', t.lower()).replace(' ', '-')


def build(root=ROOT):
    recs = records(root)
    return index_text(recs), catalog_text(recs)


def main():
    idx, cat = build()
    (ROOT / 'index.jsonl').write_text(idx, encoding='utf-8')
    (ROOT / 'catalog.md').write_text(cat, encoding='utf-8')
    print(f'index.jsonl: {idx.count(chr(10))} records, {len(idx) // 1024} KB; catalog.md: {len(cat) // 1024} KB')


if __name__ == '__main__':
    main()
