"""Helpers for the mdfromx.com cache (data/mdfromx/<id>.md)."""
import os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, 'data', 'mdfromx')


def load_raw(pid):
    p = os.path.join(CACHE, pid + '.md')
    return open(p, encoding='utf-8').read() if os.path.exists(p) else None


def clean_mdfromx(raw):
    """Drop mdfromx chrome (post heading, Source/Date/Stats header); keep the content, images, links, quote and media lines."""
    lines = raw.replace('\r', '').split('\n')
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and re.match(r'^## (Post|Reply|Thread)\b.*· \d+/\d+', lines[i]):
        i += 1
        while i < len(lines) and (not lines[i].strip() or re.match(r'^(Source|Date|Stats):', lines[i])):
            i += 1
    body = '\n'.join(lines[i:]).strip()
    body = re.sub(r'\n---\s*$', '', body).strip()
    return body


def demote(md, n):
    """Push ATX headings down n levels (max 6), skipping fenced code."""
    out, fence = [], False
    for l in md.split('\n'):
        if re.match(r'^\s*(```|~~~)', l):
            fence = not fence
        m = None if fence else re.match(r'^(#{1,6})(\s+.*)$', l)
        out.append('#' * min(6, len(m.group(1)) + n) + m.group(2) if m else l)
    return '\n'.join(out)
