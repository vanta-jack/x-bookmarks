# usage: python3 grab.py <name>  -> saves the newest X tool result JSON to raw/<name>.json, prints meta + count
# write_to_file results are either inline (one file) or a small stub + a large sibling written just before it.
import json,os,sys,glob
A='/cursor/stores/user/grok-bot/agents/d1de5850-a944-4f0a-a2f6-b8a430fb480d/assets/'
def parse(f):
    s=open(f).read()
    if '{"data"' not in s and '{"errors"' not in s: return None
    i=s.index('{"data"') if '{"data"' in s else s.index('{"errors"')
    j=s.rindex('}')+1
    while j>i:
        try: return json.loads(s[i:j])
        except Exception: j=s.rindex('}',i,j-1)+1 if s.rfind('}',i,j-1)>i else i
    return None
fs=sorted(glob.glob(A+'*.txt'),key=os.path.getmtime,reverse=True)[:2]
d=parse(fs[0]); f=fs[0]
if d is None: f=max(fs,key=os.path.getsize); d=parse(f)
json.dump(d,open('/workspace/bookmarks-desk/raw/%s.json'%sys.argv[1],'w'))
print(f, d.get('meta'), len(d.get('data',[])), d.get('errors'))
