#!/usr/bin/env python3
"""Fetch each bookmarked post as Markdown from mdfromx.com (x.md) into data/mdfromx/<id>.md.

URL pattern: swap the host of the post URL (x.com -> mdfromx.com), keep the path.
Query used: thread=off&replies=off&full=true  (just the post, with date/stats header and media).
Reruns skip ids already cached. Failures are logged to data/mdfromx/failures.log.

Usage:
  python3 scripts/fetch_mdfromx.py                 # fetch everything not cached
  python3 scripts/fetch_mdfromx.py --refetch       # ignore the cache
  python3 scripts/fetch_mdfromx.py --ids 123 456   # only these ids
  python3 scripts/fetch_mdfromx.py --workers 4 --retries 5
"""
import argparse, json, os, random, re, sys, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data', 'bookmarks.json')
OUT = os.path.join(ROOT, 'data', 'mdfromx')
LOG = os.path.join(OUT, 'failures.log')
QUERY = 'thread=off&replies=off&full=true'
UA = 'vanta-bookmarks-vault/1.0 (personal bookmark vault; contact via github.com/vanta-jack)'
lock = threading.Lock()


def url_for(b):
    m = re.match(r'https?://(?:www\.)?(?:x|twitter)\.com(/[^?#]+)', b['url'])
    path = m.group(1) if m else f"/{b['author_handle'].lstrip('@')}/status/{b['id']}"
    return f'https://mdfromx.com{path}?{QUERY}'


def has_content(md):
    body = re.sub(r'^## Post · .*$', '', md, flags=re.M)
    body = re.sub(r'^(Source|Date|Stats):.*$', '', body, flags=re.M)
    return bool(body.strip())


def fetch(b, retries):
    url = url_for(b)
    last = ''
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers={'Accept': 'text/markdown', 'User-Agent': UA})
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                md = r.read().decode('utf-8', 'replace')
                warn = r.headers.get('x-warnings', '0')
            if not has_content(md):
                return None, f'empty body (x-warnings={warn})'
            return md, ''
        except urllib.error.HTTPError as e:
            last = f'HTTP {e.code}'
            if e.code in (400, 404, 405, 406):
                try:
                    last += ' ' + e.read().decode('utf-8', 'replace')[:200].replace('\n', ' ')
                except Exception:
                    pass
                return None, last
            wait = float(e.headers.get('Retry-After') or 0) if e.code == 429 else 0
            wait = max(wait, min(60, 2 ** attempt * 2)) + random.random()
        except Exception as e:
            last = f'{type(e).__name__}: {e}'
            wait = min(60, 2 ** attempt * 2) + random.random()
        if attempt < retries:
            time.sleep(wait)
    return None, last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--retries', type=int, default=5)
    ap.add_argument('--refetch', action='store_true')
    ap.add_argument('--ids', nargs='*')
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    bs = json.load(open(DATA))['bookmarks']
    if a.ids:
        bs = [b for b in bs if b['id'] in set(a.ids)]
    todo = [b for b in bs if a.refetch or not os.path.exists(os.path.join(OUT, b['id'] + '.md'))]
    print(f'{len(bs)} bookmarks, {len(bs) - len(todo)} cached, {len(todo)} to fetch', flush=True)
    ok = fail = 0
    fails = []
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(fetch, b, a.retries): b for b in todo}
        for i, f in enumerate(as_completed(futs), 1):
            b = futs[f]
            md, err = f.result()
            if md is not None:
                with open(os.path.join(OUT, b['id'] + '.md'), 'w', encoding='utf-8') as fh:
                    fh.write(md)
                ok += 1
            else:
                fail += 1
                fails.append((b['id'], err))
            if i % 50 == 0:
                print(f'  {i}/{len(todo)} ok={ok} fail={fail}', flush=True)
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    with open(LOG, 'a') as fh:
        for i, e in fails:
            fh.write(f'{stamp}\t{i}\t{e}\n')
    print(f'done: ok={ok} fail={fail}')
    for i, e in fails:
        print('FAIL', i, e)
    return 1 if fail else 0


if __name__ == '__main__':
    sys.exit(main())
