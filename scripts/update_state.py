"""After a refresh: record run in state.json (known_ids, last_run, totals). Run last."""
import json,datetime
st=json.load(open('state.json'));m=json.load(open('raw/merged.json'))
now=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec='seconds')
known=set(st.get('known_ids',[]));order=m['order'];new=[i for i in order if i not in known]
removed=[i for i in known if i not in set(order)]
st['known_ids']=order;st['total']=len(order);st['last_run']=now
st['newest_bookmark_id']=order[0] if order else None
st.setdefault('runs',[]).append({'at':now,'fetched':len(order),'new':len(new),'no_longer_bookmarked':len(removed)})
json.dump(st,open('state.json','w'),ensure_ascii=False,indent=1)
print('fetched',len(order),'new',len(new),'removed',len(removed))
