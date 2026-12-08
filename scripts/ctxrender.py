"""Render the conversation around a bookmark (data/mdfromx/ctx/<id>.json) as Markdown sections.

Sections, in body order: Upstream (parents, root first), Bookmarked post, Thread (author's continuation),
Quoted, Reposted, Replies. Upstream and Thread posts are translation-first when data/translation_context.json holds an
English translation for the tweet id; Replies are shown in the original language.
"""
import hashlib, json, os, re
import mdx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CTX_DIR = os.path.join(mdx.CACHE, 'ctx')
TCTX_PATH = os.path.join(ROOT, 'data', 'translation_context.json')
NON_TEXT_LANGS = {'', 'en', 'und', 'qme', 'qht', 'qam', 'qct', 'qst', 'zxx', 'art', None}


def sha1(t):
    return hashlib.sha1(t.encode()).hexdigest()


def load_ctx(pid):
    p = os.path.join(CTX_DIR, pid + '.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None


def load_tctx():
    return json.load(open(TCTX_PATH, encoding='utf-8')) if os.path.exists(TCTX_PATH) else {}


def split_quote(content):
    """Split the cleaned mdfromx body into (post, quoted-block). The quote block is the '> **Quoted post**' blockquote."""
    lines = content.split('\n')
    for i, l in enumerate(lines):
        if re.match(r'^>\s*\*\*Quoted post\*\*\s*$', l):
            rest = lines[i + 1:]
            while rest and rest[0].strip() in ('>', ''):
                rest = rest[1:]
            return '\n'.join(lines[:i]).strip(), '\n'.join(rest).strip()
    return content, ''


def sections(ctx):
    """Classify the compact posts: returns dict(upstream, thread, replies, main, tomb_up, tomb_thread, tomb_reply)."""
    r = {'upstream': [], 'thread': [], 'replies': [], 'main': None, 'tomb_up': 0, 'tomb_thread': 0, 'tomb_reply': 0}
    for p in ctx['posts']:
        c = p.get('context')
        if p.get('type') == 'tombstone':
            r[{'parent': 'tomb_up', 'thread': 'tomb_thread'}.get(c, 'tomb_reply')] += 1
        elif c == 'post':
            r['main'] = p
        elif c == 'parent':
            r['upstream'].append(p)
        elif c == 'thread':
            r['thread'].append(p)
        elif c == 'reply':
            r['replies'].append(p)
    r['upstream'].sort(key=lambda p: _ts(p))  # root first
    r['thread'].sort(key=lambda p: _ts(p))
    return r


def _ts(p):
    from email.utils import parsedate_to_datetime
    try:
        return parsedate_to_datetime(p['created_at']).timestamp()
    except Exception:
        return 0


def needs_translation(p):
    """Context post whose X language tag is not English and which has text."""
    return p.get('lang') not in NON_TEXT_LANGS and bool((p.get('text') or '').strip())


def _num(n):
    return f'{n:,}' if isinstance(n, int) else None


def _media(p):
    out = []
    for m in p.get('media', []):
        if m.get('type') == 'photo':
            out.append(f'![image]({m["url"]})')
        else:
            v = sorted(m.get('variants') or [], key=lambda x: x.get('bitrate') or 0)
            url = (v[-1]['url'] if v else m.get('url'))
            if url:
                out.append(f'[{m.get("type") or "video"}]({url})')
            if m.get('thumbnail_url'):
                out.append(f'![{m.get("type") or "video"} thumbnail]({m["thumbnail_url"]})')
    return '\n\n'.join(out)


def _nested_quote(q):
    if not q or q.get('type') == 'tombstone':
        return '> **Quoted post** is unavailable.' if q else ''
    head = f'> **Quoted post** — **{q.get("name") or ""}** @{q.get("handle")}'
    body = mdx.demote((q.get('text') or '').strip(), 4)
    lines = [head, '>'] + ['> ' + l if l else '>' for l in body.split('\n')]
    m = _media(q)
    if m:
        lines += ['>'] + ['> ' + l if l else '>' for l in m.split('\n')]
    if q.get('url'):
        lines += ['>', f'> [Source]({q["url"]})']
    return '\n'.join(lines)


def post_text(p, tctx, lang_name, translate=True):
    """Text of a context post: translation-first when a cached English translation exists. Returns (markdown, missing_translation)."""
    text = mdx.demote((p.get('text') or '').strip(), 4)
    missing = False
    tr = tctx.get(p.get('id')) if translate else None
    if tr and tr.get('sha') == sha1(p.get('text') or '') and tr.get('en', '').strip().replace('\u2066', '') == (p.get('text') or '').strip().replace('\u2066', ''):
        return text, False  # already English (the X language tag was wrong)
    if tr and tr.get('sha') == sha1(p.get('text') or '') and tr.get('en', '').strip():
        lname = lang_name(p.get('lang'))
        return f'#### English translation\n\n{mdx.demote(tr["en"].strip(), 4)}\n\n---\n\n#### Original ({lname})\n\n{text}', False
    if translate and needs_translation(p):
        missing = True
        text = '> English translation not yet available for this post.\n\n' + text
    return text, missing


def render_post(p, heading, fmt_date, tctx, lang_name, translate=True, tag_lang=False):
    stats = [(f'{_num(p.get("likes"))} like' + ('' if p.get('likes') == 1 else 's')) if _num(p.get('likes')) else None,
             (f'{_num(p.get("reposts"))} repost' + ('' if p.get('reposts') == 1 else 's')) if _num(p.get('reposts')) else None,
             (f'{_num(p.get("replies"))} repl' + ('y' if p.get('replies') == 1 else 'ies')) if _num(p.get('replies')) else None]
    meta = [x for x in [p.get('name'), f'[Source]({p["url"]})' if p.get('url') else None] if x] + [x for x in stats if x]
    if tag_lang and needs_translation(p):
        meta.append(f'lang: {p["lang"]}, original text')
    h = f'### {heading} @{p.get("handle")} — {fmt_date(p["created_at"])}' if p.get('created_at') else f'### {heading} @{p.get("handle")}'
    text, missing = post_text(p, tctx, lang_name, translate)
    parts = [h.replace('###  ', '### '), '', '*' + ' · '.join(meta) + '*', '']
    if text.strip():
        parts += [text, '']
    m = _media(p)
    if m:
        parts += [m, '']
    nq = _nested_quote(p.get('quote'))
    if nq:
        parts += [nq, '']
    return '\n'.join(parts).rstrip() + '\n', missing
