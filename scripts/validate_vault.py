#!/usr/bin/env python3
"""Validate bookmarks/*.md frontmatter against the schema and data/bookmarks.json."""
import glob, json, os, re, sys, yaml, datetime, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLOWED = {'id','url','author_handle','topics','date_posted','date_saved','links','type','quoted_url','quoted_author_handle','time_sensitive','deadline','offer_status','language','english_translated'}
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
    if fm.get('english_translated') is True and not ('## English translation' in body and re.search(r'\n## Original \(', body)): errs.append((name, 'translated flag without translation-first layout'))
    if fm.get('english_translated') is False and '## English translation' in body: errs.append((name, 'translation layout without flag'))
    if fm.get('english_translated') is True and body.index('## English translation') > body.index('\n## Original ('): errs.append((name, 'original before translation'))
    C['lang:' + str(lg)] += 1; C['translated'] += bool(fm.get('english_translated'))
    if fm['type'] not in ('post','long-post','article'): errs.append((name,'type'))
    if fm['time_sensitive'] and fm.get('offer_status') not in ('live','expired'): errs.append((name,'offer_status'))
    if not fm['time_sensitive'] and ('offer_status' in fm or 'deadline' in fm): errs.append((name,'offer on non-ts'))
    C['saved'] += 'date_saved' in fm; C['ts'] += bool(fm['time_sensitive']); C['deadline'] += 'deadline' in fm
    C[fm.get('offer_status','-')] += 1; C['quoted'] += 'quoted_url' in fm; C[fm['type']] += 1
print(len(fs), 'files, records', n, dict(C)); print('errors:', errs[:10], len(errs))
sys.exit(1 if errs or len(fs) != n else 0)
