#!/usr/bin/env python3
"""Validate bookmarks/*.md frontmatter against the schema and data/bookmarks.json."""
import glob, json, os, re, sys, yaml, datetime, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLOWED = {'id','url','author_handle','topics','date_posted','date_saved','links','type','quoted_url','quoted_author_handle','time_sensitive','deadline','offer_status','language','english_translated','is_reply','upstream_url','upstream_count_included','thread_count_included','reply_count_included','thread_status'}
REQ = {'id','url','author_handle','topics','date_posted','links','type','time_sensitive','language','english_translated'}
n = len(json.load(open(os.path.join(ROOT,'data/bookmarks.json')))['bookmarks'])
fs = glob.glob(os.path.join(ROOT,'bookmarks','*.md')); errs = []
assert not [x for x in os.listdir(os.path.join(ROOT,'bookmarks')) if os.path.isdir(os.path.join(ROOT,'bookmarks',x))], 'subfolder'
C = collections.Counter()
for p in fs:
    t = open(p, encoding='utf-8').read(); assert t.startswith('---\n')
    fm = yaml.safe_load(t.split('---\n')[1]); name = os.path.basename(p)
    if set(fm) - ALLOWED: errs.append((name, 'extra', set(fm) - ALLOWED))
    if REQ - set(fm): errs.append((name, 'missing', REQ - set(fm)))
    if not isinstance(fm['id'], str) or not name.endswith(f"-{fm['id']}.md") or name != name.lower(): errs.append((name, 'name/id'))
    if not isinstance(fm['date_posted'], datetime.date): errs.append((name, 'date_posted'))
    if not isinstance(fm['topics'], list) or not fm['topics']: errs.append((name, 'topics'))
    if not isinstance(fm.get('english_translated'), bool): errs.append((name, 'english_translated not bool'))
    lg = fm.get('language')
    if not (isinstance(lg, str) and (lg == 'und' or re.fullmatch(r'[a-z]{2,3}-[A-Z]{2}', lg))): errs.append((name, 'language', lg))
    body = t.split('---\n', 2)[2]
    TR_H = re.compile(r'^#{2,4} English translation\s*$', re.M); TR_MAIN = re.compile(r'^#{2,3} English translation\s*$', re.M); OR_H = re.compile(r'^#{2,4} Original \(', re.M); SEC_H = re.compile(r'^## ', re.M)
    if fm.get('english_translated') is True and not (TR_H.search(body) and OR_H.search(body)): errs.append((name, 'translated flag without translation-first layout'))
    if fm.get('english_translated') is False and TR_MAIN.search(body): errs.append((name, 'translation layout without flag'))
    for om in OR_H.finditer(body):  # every Original heading must follow an English translation heading in the same section
        sec_start = max([x.start() for x in SEC_H.finditer(body) if x.start() <= om.start()] or [0])
        if not TR_H.search(body, sec_start, om.start()): errs.append((name, 'original before translation')); break
    for k in ('upstream_count_included', 'thread_count_included', 'reply_count_included'):
        if k in fm and not (isinstance(fm[k], int) and not isinstance(fm[k], bool) and fm[k] >= 0): errs.append((name, k))
    if 'is_reply' in fm:
        if not isinstance(fm['is_reply'], bool): errs.append((name, 'is_reply not bool'))
        if fm['is_reply'] != ('upstream_url' in fm): errs.append((name, 'upstream_url must be present exactly when is_reply'))
        if fm['is_reply'] and '\n## Upstream\n' not in body: errs.append((name, 'reply without Upstream section'))
    if fm.get('upstream_count_included', 0) and '\n## Upstream\n' not in body: errs.append((name, 'upstream count without section'))
    if fm.get('thread_count_included', 0) and '\n## Thread\n' not in body: errs.append((name, 'thread count without section'))
    if fm.get('reply_count_included', 0) and '\n## Replies\n' not in body: errs.append((name, 'reply count without section'))
    if fm.get('thread_status') not in ('pending','complete'): errs.append((name, 'thread_status missing or not pending/complete'))
    if '\n## Bookmarked post\n' not in body: errs.append((name, 'missing Bookmarked post section'))
    for k in ('is_reply', 'upstream_count_included', 'thread_count_included', 'reply_count_included'): C['has:' + k] += k in fm
    C['with_upstream'] += bool(fm.get('upstream_count_included')); C['with_thread'] += bool(fm.get('thread_count_included')); C['with_replies'] += bool(fm.get('reply_count_included')); C['is_reply'] += fm.get('is_reply') is True
    C['with_quoted_section'] += '\n## Quoted\n' in body; C['with_reposted_section'] += '\n## Reposted\n' in body
    C['lang:' + str(lg)] += 1; C['translated'] += bool(fm.get('english_translated'))
    if fm['type'] not in ('post','long-post','article'): errs.append((name,'type'))
    if fm['time_sensitive'] and fm.get('offer_status') not in ('live','expired'): errs.append((name,'offer_status'))
    if not fm['time_sensitive'] and ('offer_status' in fm or 'deadline' in fm): errs.append((name,'offer on non-ts'))
    C['saved'] += 'date_saved' in fm; C['ts'] += bool(fm['time_sensitive']); C['deadline'] += 'deadline' in fm
    C[fm.get('offer_status','-')] += 1; C['quoted'] += 'quoted_url' in fm; C[fm['type']] += 1
# index.jsonl / catalog.md must be exactly what build_index.py regenerates from bookmarks/*.md
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_index
_root = build_index.ROOT
_idx, _cat = build_index.build(_root)
for _f, _want in (('index.jsonl', _idx), ('catalog.md', _cat)):
    _p = _root / _f
    if not _p.exists(): errs.append((_f, 'missing; run scripts/build_index.py'))
    elif _p.read_text(encoding='utf-8') != _want: errs.append((_f, 'stale; run scripts/build_index.py'))
if _idx.count('\n') != n: errs.append(('index.jsonl', 'record count != bookmarks.json count'))
print(len(fs), 'files, records', n, dict(C)); print('errors:', errs[:10], len(errs))
sys.exit(1 if errs or len(fs) != n else 0)
