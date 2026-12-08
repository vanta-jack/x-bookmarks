#!/usr/bin/env python3
"""Build site/data/bookmarks.json from the YAML frontmatter + body of bookmarks/*.md.

Usage: python3 scripts/build_site.py [--commit SHA]
Requires PyYAML. The site (site/) is plain HTML/CSS/JS and reads only this JSON.
"""
import argparse, datetime as dt, json, re, subprocess, sys
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
FM = re.compile(r"\A---\n(.*?)\n---\n?(.*)\Z", re.S)

def iso(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()[:10]
    return None if v is None else str(v)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", default=None)
    a = ap.parse_args()
    commit = a.commit
    if not commit:
        try:
            commit = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        except Exception:
            commit = "unknown"
    recs, bad = [], []
    for p in sorted((ROOT / "bookmarks").glob("*.md")):
        txt = p.read_text(encoding="utf-8")
        m = FM.match(txt)
        if not m:
            bad.append(p.name); continue
        raw, body = m.group(1), m.group(2).strip()
        fm = yaml.safe_load(raw) or {}
        recs.append({
            "file": p.name,
            "id": str(fm.get("id", "")),
            "url": fm.get("url"),
            "author_handle": fm.get("author_handle"),
            "topics": fm.get("topics") or [],
            "date_posted": iso(fm.get("date_posted")),
            "date_saved": iso(fm.get("date_saved")),
            "links": fm.get("links") or [],
            "type": fm.get("type"),
            "language": fm.get("language"),
            "english_translated": bool(fm.get("english_translated")),
            "is_reply": fm.get("is_reply"),
            "upstream_url": fm.get("upstream_url"),
            "upstream_count_included": fm.get("upstream_count_included"),
            "thread_count_included": fm.get("thread_count_included"),
            "reply_count_included": fm.get("reply_count_included"),
            "quoted_url": fm.get("quoted_url"),
            "quoted_author_handle": fm.get("quoted_author_handle"),
            "time_sensitive": bool(fm.get("time_sensitive")),
            "deadline": iso(fm.get("deadline")),
            "offer_status": fm.get("offer_status"),
            "yaml": raw,
            "body": body,
        })
    if bad:
        print("no frontmatter:", bad, file=sys.stderr); sys.exit(1)
    recs.sort(key=lambda r: (r["date_posted"] or "", r["id"]), reverse=True)
    now = dt.datetime.now(dt.timezone.utc)
    out = {
        "generated_at": now.isoformat(timespec="seconds"),
        "commit": commit,
        "repo": "https://github.com/vanta-jack/x-bookmarks",
        "count": len(recs),
        "live_offers": sum(1 for r in recs if r["time_sensitive"] and r["offer_status"] == "live"),
        "records": recs,
    }
    d = ROOT / "site" / "data"; d.mkdir(parents=True, exist_ok=True)
    (d / "bookmarks.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote site/data/bookmarks.json: {len(recs)} records, {out['live_offers']} live offers, commit {commit[:7]}")

if __name__ == "__main__":
    main()
