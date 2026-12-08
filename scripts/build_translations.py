#!/usr/bin/env python3
"""Apply the English translation segments (data/translation_segments.json) to the cleaned mdfromx bodies and write
data/translations.json, keyed by post id:
  {"en": <English version of the cleaned body>, "complete": bool, "src_sha": sha1 of the source body, "applied": n, "left": n}
Segments were translated from the post text (post, quoted post, article title/body); each is found inside the mdfromx
(or, if mdfromx failed, the X-API fallback) body and replaced by its English text; links, @handles and hashtags are kept.
`complete` is true only when no non-English prose remains after replacement.

Usage: python3 scripts/build_translations.py
"""
import hashlib, html, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdx
try:
    from langdetect import detect_langs, DetectorFactory
    DetectorFactory.seed = 0
except Exception:
    detect_langs = None

ROOT = mdx.ROOT
D = json.load(open(os.path.join(ROOT, 'data/bookmarks.json'))); TCO = D.get('tco', {})
SEG = json.load(open(os.path.join(ROOT, 'data/translation_segments.json')))
LANG = json.load(open(os.path.join(ROOT, 'data/languages.json')))
URL = r'https?://[^\s)\]>]+'


def clean(t):
    t = html.unescape(t or '')
    return re.sub(r'https://t\.co/\w+', lambda m: TCO.get(m.group(0), m.group(0)) or '', t).replace('\r', '').strip()


def source_body(b):
    raw = mdx.load_raw(b['id'])
    if raw:
        body = mdx.clean_mdfromx(raw)
        if body:
            return body
    return xapi_body(b)


def xapi_body(b):
    """Fallback body from the X-API record (used when mdfromx has nothing)."""
    qd = b.get('quoted')
    parts = [clean(b.get('text')) or '(no text)']
    if b.get('article_title') or b.get('article_body'):
        parts += ['', f"**{b.get('article_title') or '(untitled)'}**", '', clean(b.get('article_body')) or '(article body not available)']
    if qd and qd.get('fetched'):
        qt = clean(qd.get('text')) or '(no text)'
        if qd.get('article_title') or qd.get('article_body'):
            qt += f"\n\n**{qd.get('article_title') or ''}**\n\n{clean(qd.get('article_body'))}"
        parts += ['', '> **Quoted post** @' + qd.get('author_handle', ''), '>', '\n'.join('> ' + l if l else '>' for l in qt.split('\n')),
                  '>', f"> Source: {qd['url']}"]
    return '\n'.join(parts)


def pattern(orig):
    toks = orig.split()
    parts = []
    for t in toks:
        seg, last = [], 0
        for m in re.finditer(URL, t):
            seg.append(re.escape(t[last:m.start()])); seg.append(URL); last = m.end()
        seg.append(re.escape(t[last:]))
        parts.append(''.join(seg))
    return re.compile(r'(?:\s|>)*'.join(parts))


TRAIL = re.compile(r'(?:\s*(?:' + URL + r'))+\s*$')


def apply(body, orig, en):
    """Replace orig by en inside body. Falls back to ignoring trailing links (mdfromx drops the quote permalink / media
    links X appends to the text), then to paragraph-by-paragraph replacement when both sides have the same paragraphs."""
    nb, ok = _apply1(body, orig, en)
    if ok:
        return nb, True
    o2, e2 = TRAIL.sub('', orig), TRAIL.sub('', en)
    if o2 != orig and o2.strip():
        nb, ok = _apply1(body, o2, e2)
        if ok:
            return nb, True
    po, pe = [x for x in re.split(r'\n\s*\n', o2) if x.strip()], [x for x in re.split(r'\n\s*\n', e2) if x.strip()]
    if len(po) == len(pe) and len(po) > 1:
        hit = 0
        for a, e in zip(po, pe):
            body, ok = _apply1(body, a.strip(), e.strip())
            hit += ok
        if hit == len(po):
            return body, True
    return body, False


def _apply1(body, orig, en):
    pat = pattern(orig)
    m = pat.search(body)
    if not m:
        return body, False
    line_start = body.rfind('\n', 0, m.start()) + 1
    quoted = body[line_start:m.start()].lstrip().startswith('>')
    new = en
    if quoted:
        new = '\n'.join(('> ' + l if l else '>') for l in en.split('\n'))
        new = new[2:] if new.startswith('> ') else new  # prefix already present before the match
    # keep the body's own URLs where counts agree
    ou = re.findall(URL, orig); bu = re.findall(URL, m.group(0)); eu = re.findall(URL, new)
    if ou and len(ou) == len(bu):
        mp = dict(zip(ou, bu))
        new = re.sub(URL, lambda x: mp.get(x.group(0), x.group(0)), new)
    return body[:m.start()] + new + body[m.end():], True


def prose(body):
    t = re.sub(r'!\[[^\]]*\]\([^)]*\)|\[[^\]]*\]\([^)]*\)|' + URL, ' ', body)
    t = re.sub(r'(?m)^[> ]*(Video:|Variants:|Source:|\*\*Quoted post\*\*).*$', ' ', t)
    t = re.sub(r'[@#]\w+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def non_english(body):
    t = prose(body)
    a = [c for c in t if c.isalpha()]
    if len(a) < 4:
        return False
    nl = sum(1 for c in a if ord(c) > 0x250) / len(a)
    if nl > 0.15:
        return True
    if detect_langs and len(t) >= 25:
        try:
            d = detect_langs(t)[0]
            return str(d.lang) != 'en' and d.prob > 0.9
        except Exception:
            pass
    return False


def main():
    out = {}
    for b in D['bookmarks']:
        pid = b['id']; body = source_body(b)
        segs = SEG.get(pid, {})
        cur, applied = body, 0
        order = ['A', 'T', 'QA', 'QT', 'P', 'Q']  # long blocks first so shorter texts inside them are not hit twice
        for k in order:
            s = segs.get(k)
            if s:
                cur, ok = apply(cur, s['orig'], s['en'])
                applied += ok
        need = LANG.get(pid, {}).get('language', 'en-US') != 'en-US' or bool(segs)
        left = non_english(cur) if applied or need else False
        if applied or segs:
            out[pid] = {'en': cur, 'complete': bool(applied) and not left, 'src_sha': hashlib.sha1(body.encode()).hexdigest(),
                        'applied': applied, 'segments': len(segs), 'left': bool(left)}
    json.dump(out, open(os.path.join(ROOT, 'data/translations.json'), 'w'), ensure_ascii=False, indent=1, sort_keys=True)
    comp = sum(1 for v in out.values() if v['complete'])
    print(f'{len(out)} posts with translation segments; complete: {comp}; incomplete: {len(out) - comp}')


if __name__ == '__main__':
    main()
