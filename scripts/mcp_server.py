#!/usr/bin/env python3
"""Read-only MCP server (stdio) over the x-bookmarks vault. Standard library only, no install.

  python3 scripts/mcp_server.py            # speaks newline-delimited JSON-RPC 2.0 on stdin/stdout (MCP stdio transport)

Tools (all read-only, backed by scripts/bm.py and the committed files; no network, no writes):
  search_bookmarks(query, lang, topic, type, handle, live_offers, since, limit, include_replies, any_term)
  get_bookmark(ref, part, english_only, include_frontmatter)
  list_topics(primary_only)
  list_offers(status, topic, limit)

Client config example (Claude Desktop / Cursor / Muse-style mcpServers):
  {"mcpServers": {"x-bookmarks": {"command": "python3", "args": ["/path/to/x-bookmarks/scripts/mcp_server.py"]}}}

GATE: this server only READS the committed data. Refreshing it (new bookmarks, mdfromx fetches, translations, offer re-checks)
is done by vanta-jack's Grok Bot / Grok Build. An agent without access to it must NOT work around that (no own X API keys,
scraping, logged-in sessions, alternate fetch services, or re-running scripts/pipeline/*); stop and route the request to
vanta-jack (GitHub @vanta-jack, X @thevantajack). See AGENTS.md.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bm  # noqa: E402

PROTOCOL = '2025-06-18'
GATE = ('Read-only data. Refreshing is done by vanta-jack\'s Grok Bot / Grok Build; agents without it must not work around that '
        '(no own X API keys, scraping, logged-in sessions, alternate fetch services, re-running scripts/pipeline). Ask vanta-jack (GitHub @vanta-jack, X @thevantajack).')
RO = {'readOnlyHint': True, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False}

TOOLS = [
    {'name': 'search_bookmarks',
     'description': 'Search VANTA\'s X bookmarks (English translations + original text). Compact results: id, handle, date, topics, English snippet, x.com URL, note path. Terms are ANDed (substring, case-insensitive). ' + GATE,
     'inputSchema': {'type': 'object', 'properties': {
         'query': {'type': 'string', 'description': 'Search terms; quote phrases with "double quotes"'},
         'lang': {'type': 'string', 'description': 'Language tag or prefix, e.g. ja-JP, ja, zh-CN'},
         'topic': {'type': 'string', 'description': 'Topic substring'},
         'type': {'type': 'string', 'enum': ['post', 'long-post', 'article']},
         'handle': {'type': 'string'},
         'live_offers': {'type': 'boolean', 'description': 'Only time-sensitive posts still live today (Asia/Manila)'},
         'since': {'type': 'string', 'description': 'YYYY-MM-DD or Nd (e.g. 14d), by date posted'},
         'limit': {'type': 'integer', 'default': 10, 'minimum': 1, 'maximum': 100},
         'include_replies': {'type': 'boolean'}, 'any_term': {'type': 'boolean'}}},
     'annotations': RO},
    {'name': 'get_bookmark',
     'description': 'Get one bookmark note (frontmatter + body) by tweet id, x.com URL or file name. Use part=["post"] and english_only=true for just the bookmarked post in English.',
     'inputSchema': {'type': 'object', 'required': ['ref'], 'properties': {
         'ref': {'type': 'string', 'description': 'Tweet id, x.com status URL, or bookmarks/<file>.md'},
         'part': {'type': 'array', 'items': {'type': 'string', 'enum': bm.SECTION_ORDER}, 'description': 'Limit to these sections'},
         'english_only': {'type': 'boolean', 'description': 'Drop original-language blocks that follow an English translation'},
         'include_frontmatter': {'type': 'boolean', 'default': True}}},
     'annotations': RO},
    {'name': 'list_topics',
     'description': 'Topic counts across all bookmarks (with how many live offers per topic).',
     'inputSchema': {'type': 'object', 'properties': {'primary_only': {'type': 'boolean', 'description': 'Count only each bookmark\'s first topic'}}},
     'annotations': RO},
    {'name': 'list_offers',
     'description': 'Time-sensitive bookmarks (credit offers, promos) with deadlines, status recomputed against today in Asia/Manila. Deadlines are as stated in the posts and unverified.',
     'inputSchema': {'type': 'object', 'properties': {
         'status': {'type': 'string', 'enum': ['live', 'expired', 'all'], 'default': 'live'},
         'topic': {'type': 'string'}, 'limit': {'type': 'integer', 'minimum': 0, 'description': '0 = all'}}},
     'annotations': RO},
]


def call_tool(name, a):
    if name == 'search_bookmarks':
        lim = max(1, min(int(a.get('limit', 10)), 100))
        return bm.search(a.get('query', ''), a.get('lang'), a.get('topic'), a.get('type'), bool(a.get('live_offers')), a.get('since'),
                         a.get('handle'), lim, bool(a.get('include_replies')), bool(a.get('any_term')))
    if name == 'get_bookmark':
        return bm.get(a['ref'], a.get('part') or None, bool(a.get('english_only')), a.get('include_frontmatter', True))
    if name == 'list_topics':
        return bm.topics(bool(a.get('primary_only')))
    if name == 'list_offers':
        return bm.offers(a.get('status', 'live'), a.get('topic'), int(a.get('limit', 0)))
    raise ValueError(f'unknown tool {name}')


def handle(msg):
    method, mid = msg.get('method'), msg.get('id')
    if method == 'initialize':
        v = (msg.get('params') or {}).get('protocolVersion') or PROTOCOL
        return {'protocolVersion': v, 'capabilities': {'tools': {'listChanged': False}},
                'serverInfo': {'name': 'x-bookmarks', 'version': '1.0.0'},
                'instructions': 'Read-only query tools over VANTA\'s X bookmarks. ' + GATE}
    if method == 'ping':
        return {}
    if method == 'tools/list':
        return {'tools': TOOLS}
    if method == 'tools/call':
        p = msg.get('params') or {}
        try:
            res = call_tool(p.get('name'), p.get('arguments') or {})
            text = json.dumps(res, ensure_ascii=False, indent=1)
            return {'content': [{'type': 'text', 'text': text}], 'isError': False}
        except Exception as e:  # tool errors are reported in-band
            return {'content': [{'type': 'text', 'text': f'error: {e}'}], 'isError': True}
    if mid is None:
        return None  # notification (e.g. notifications/initialized)
    raise LookupError(method)


def serve(inp=sys.stdin, out=sys.stdout):
    for line in inp:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            out.write(json.dumps({'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'parse error'}}) + '\n')
            out.flush()
            continue
        if 'method' not in msg:
            continue  # a response from the client; nothing to do
        try:
            result = handle(msg)
        except LookupError:
            if msg.get('id') is not None:
                out.write(json.dumps({'jsonrpc': '2.0', 'id': msg['id'], 'error': {'code': -32601, 'message': 'method not found'}}) + '\n')
                out.flush()
            continue
        if msg.get('id') is not None and result is not None:
            out.write(json.dumps({'jsonrpc': '2.0', 'id': msg['id'], 'result': result}, ensure_ascii=False) + '\n')
            out.flush()


if __name__ == '__main__':
    serve()
