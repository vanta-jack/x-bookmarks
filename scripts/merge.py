"""Merge raw bookmark pages (+hydration) into raw/merged.json: posts in bookmark order, users, included posts."""
import json,glob,os,re
R='raw'
def pages():
    fs=[f for f in glob.glob(R+'/p25_*.json')]
    return sorted(glob.glob(R+'/inc_new_*.json'))+sorted(fs,key=lambda x:int(re.findall(r'_(\d+)\.json',x)[0]))
full={};users={};inc={};errs=[]
extra=[R+'/page1.json']+glob.glob(R+'/hydrate*.json')
for f in extra:
    if not os.path.exists(f): continue
    d=json.load(open(f))
    for x in d.get('data',[]): full[x['id']]=x
    for u in d.get('includes',{}).get('users',[]): users[u['id']]=u
    for p in d.get('includes',{}).get('posts',[]): inc[p['id']]=p
order=[];posts={}
for f in pages():
    d=json.load(open(f))
    for x in d.get('data',[]):
        if x['id'] in posts: continue
        order.append(x['id'])
        posts[x['id']]=full.get(x['id'],x) if 'author_id' not in x else x
    for u in d.get('includes',{}).get('users',[]): users[u['id']]=u
    for p in d.get('includes',{}).get('posts',[]): inc[p['id']]=p
    errs+=d.get('errors',[])
json.dump({'order':order,'posts':posts,'users':users,'included':inc,'errors':errs},open(R+'/merged.json','w'))
print(len(order),'posts',len(users),'users',len(inc),'included',len(errs),'errors')
