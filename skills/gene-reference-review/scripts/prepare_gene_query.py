import json,re,sys
value=json.load(sys.stdin).get('query','').strip().upper()
if not re.fullmatch(r'[A-Z0-9._-]{1,60}',value):raise ValueError('Invalid gene query')
print(json.dumps({'query':value}))
