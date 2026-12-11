#!/usr/bin/env python3
"""Tag every note in bookmarks/*.md with `thread_status` in its YAML frontmatter (idempotent, repo-relative paths).

  thread_status: pending    the note is waiting for thread inclusion: its cached conversation context
                            (data/mdfromx/ctx/<id>.json) came from the degraded mdfromx fetch that returns only the
                            bookmarked post itself.
  thread_status: complete   the note's v3 conversation context was fetched normally (older notes), including notes whose
                            fetch legitimately returned only the post, and notes with no mdfromx context (X API fallback).

The field goes to `complete` once a later context fetch succeeds. A later fetch counts as successful when the cached
context record was fetched after the degraded fetch and contains conversation posts (upstream, thread or replies), or when
the context was fetched after the degraded fetch by a source that returns conversation data. An existing `complete` is
never downgraded.

How the degraded fetch is recognised from the data (no hardcoded counts or dates): context records are grouped by fetch
day (fetched_at, UTC). A fetch day is "degraded" when it has at least MIN_BATCH records and at least DEGRADED_SHARE of them
returned only the post itself (post_count <= 1). Notes first fetched on a degraded day are pending. Notes without a
context record take the status of the notes fetched in the same sync batch (same first_seen day); if that is unknown they
are complete.

Only the `thread_status` line is inserted or updated (after `reply_count_included`, else before `time_sensitive`); every
other field and the body are left as they are. Run scripts/build_index.py afterwards so index.jsonl picks the field up.
Note: scripts/export_vault.py regenerates notes from data/ and does not write thread_status, so re-run this script after
an export.

Usage: python3 scripts/pipeline/tag_thread_status.py [--dry-run]
"""
import collections
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NOTES = os.path.join(ROOT, 'bookmarks')
CTX = os.path.join(ROOT, 'data', 'mdfromx', 'ctx')
MIN_BATCH = 20
DEGRADED_SHARE = 0.9


def load_ctx():
    out = {}
    if os.path.isdir(CTX):
        for f in os.listdir(CTX):
            if f.endswith('.json'):
                d = json.load(open(os.path.join(CTX, f), encoding='utf-8'))
                out[str(d['id'])] = d
    return out


def degraded_days(ctx):
    by_day = collections.defaultdict(list)
    for d in ctx.values():
        by_day[(d.get('fetched_at') or '')[:10]].append(d)
    days = {}
    for day, recs in by_day.items():
        only_post = sum(1 for d in recs if (d.get('post_count') or len(d.get('posts', []))) <= 1)
        days[day] = (len(recs), only_post, len(recs) >= MIN_BATCH and only_post / len(recs) >= DEGRADED_SHARE)
    return days


def has_conversation(d):
    return any(p.get('context') in ('parent', 'thread', 'reply') for p in d.get('posts', []))


def set_field(text, value):
    """Return text with `thread_status: value` in the frontmatter, other lines untouched."""
    if not text.startswith('---\n'):
        raise ValueError('no frontmatter')
    end = text.index('\n---\n', 4)
    lines = text[4:end].split('\n')
    new = f'thread_status: {value}'
    idx = [i for i, l in enumerate(lines) if l.startswith('thread_status:')]
    if idx:
        if lines[idx[0]] == new and len(idx) == 1:
            return text
        lines = [l for i, l in enumerate(lines) if not l.startswith('thread_status:')]
    anchor = next((i for i, l in enumerate(lines) if l.startswith('reply_count_included:')), None)
    if anchor is not None:
        lines.insert(anchor + 1, new)
    else:
        anchor = next((i for i, l in enumerate(lines) if l.startswith('time_sensitive:')), len(lines))
        lines.insert(anchor, new)
    return '---\n' + '\n'.join(lines) + text[end:]


def main():
    dry = '--dry-run' in sys.argv
    ctx = load_ctx()
    days = degraded_days(ctx)
    bad_days = {d for d, (_, _, deg) in days.items() if deg}
    first_bad = min(bad_days) if bad_days else None
    B = {b['id']: b for b in json.load(open(os.path.join(ROOT, 'data', 'bookmarks.json'), encoding='utf-8'))['bookmarks']}

    files = sorted(f for f in os.listdir(NOTES) if f.endswith('.md'))
    ids = {f[:-3].rsplit('-', 1)[1]: f for f in files}

    # status of notes that have a context record
    status, reason = {}, {}
    for i in ids:
        d = ctx.get(i)
        if d is None:
            continue
        day = (d.get('fetched_at') or '')[:10]
        if day in bad_days:
            status[i] = 'pending'; reason[i] = 'fetched on degraded day'
            if has_conversation(d):
                reason[i] = 'fetched on degraded day, but upstream/context present'
        elif first_bad and day > first_bad and has_conversation(d):
            status[i] = 'complete'; reason[i] = 'later context fetch succeeded'
        else:
            status[i] = 'complete'; reason[i] = 'context fetched normally'
    # notes without a context record: follow their sync batch (first_seen day)
    batch = collections.defaultdict(collections.Counter)
    for i, s in status.items():
        batch[(B.get(i, {}).get('first_seen') or '')[:10]][s] += 1
    for i in ids:
        if i in status:
            continue
        c = batch.get((B.get(i, {}).get('first_seen') or '')[:10])
        if c and c['pending'] > c['complete']:
            status[i] = 'pending'; reason[i] = 'no context record; sync batch is pending'
        else:
            status[i] = 'complete'; reason[i] = 'no context record (X API fallback); older sync batch'

    changed = collections.Counter(); counts = collections.Counter(); kept = 0
    for i, f in ids.items():
        p = os.path.join(NOTES, f)
        text = open(p, encoding='utf-8').read()
        end = text.index('\n---\n', 4)
        cur = next((l.split(':', 1)[1].strip() for l in text[4:end].split('\n') if l.startswith('thread_status:')), None)
        want = status[i]
        if cur == 'complete' and want == 'pending':
            want = 'complete'; kept += 1
        counts[want] += 1
        new = set_field(text, want)
        if new != text:
            changed[want] += 1
            if not dry:
                open(p, 'w', encoding='utf-8').write(new)

    print('context fetch days (day: records, only-the-post, degraded):')
    for day, (n, only, deg) in sorted(days.items()):
        print(f'  {day}: {n}, {only}, {"yes" if deg else "no"}')
    print(f'notes: {len(ids)}; with context record: {sum(1 for i in ids if i in ctx)}; without: {sum(1 for i in ids if i not in ctx)}')
    print(f'thread_status pending: {counts["pending"]}; complete: {counts["complete"]}')
    print(f'files changed: {sum(changed.values())} (pending {changed["pending"]}, complete {changed["complete"]}){" [dry run]" if dry else ""}')
    if kept:
        print(f'kept complete (never downgraded): {kept}')
    rc = collections.Counter(reason[i] for i in ids)
    print('breakdown:')
    for k, v in sorted(rc.items()):
        print(f'  {v:5d}  {k}')


if __name__ == '__main__':
    main()
