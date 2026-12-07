"""Exercise every original network MCP capability through the HTTP harness."""
import json,time
from pathlib import Path
import httpx
cases=[('ensembl_lookup_gene',{'query':'FBN1'}),('ensembl_gene_phenotypes',{'ensembl_id':'ENSG00000166147'}),('hpo_get_term',{'hpo_id':'HP:0001166'}),('hpo_search',{'query':'Arachnodactyly'}),('compare_hpo_ids',{'hpo_ids':['HP:0001166','HP:0001250']})]
results=[]
with httpx.Client(base_url='http://127.0.0.1:8520',timeout=35) as client:
 for tool,args in cases:
  run=client.post('/api/tools/call',json={'tool':tool,'arguments':args}).json()
  assert run['status']=='waiting_approval',run
  run=client.post('/api/runs/'+run['id']+'/approval',json={'allow':True}).json()
  started=time.monotonic()
  while run['status']=='running' and time.monotonic()-started<40:
   time.sleep(.5);run=client.get('/api/runs/'+run['id']).json()
  value=run.get('outputs',{}).get('manual_result',{}).get('data')
  row={'tool':tool,'status':run['status'],'reason':run['stop_reason'],'passed':run['status']=='completed' and bool(value),'run_id':run['id'],'result_items':len(value) if isinstance(value,list) else None}
  results.append(row);print(row,flush=True)
Path('docs/NETWORK_RESULTS.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
assert all(r['passed'] for r in results)
