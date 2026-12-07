import json,re,sys
ids=json.load(sys.stdin).get('ids',[])
if not isinstance(ids,list) or len(ids)>100 or any(not isinstance(i,str) or not re.fullmatch(r'HP:\d{7}',i) for i in ids):raise ValueError('Invalid HPO set')
print(json.dumps({'ids':sorted(set(ids))}))
