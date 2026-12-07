"""Content acceptance through the real HTTP chat; never equate status to quality.

Uses only synthetic questions/public source reads. Approvals are explicit fixture
choices; normal UI still pauses. Results may be written outside the repo via --out.
"""
import argparse
import json
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import httpx

CASES=[
 {'name':'cftr','question':'Что такое CFTR?','status':'completed','record':('CFTR','ENSG00000001626'),'citations':['genes-002']},
 {'name':'tp53','question':'Что известно о TP53?','status':'completed','record':('TP53','ENSG00000141510'),'citations':['genes-003']},
 {'name':'long','question':'Расскажи о CFTR. '+('Пожалуйста, используй только проверяемые фрагменты базы и покажи точную справочную запись. '*5),'status':'completed','record':('CFTR','ENSG00000001626')},
 {'name':'followup','question':'А какой у него идентификатор Ensembl? Покажи код этого гена.','status':'completed','record':('CFTR','ENSG00000001626'),'followup':True},
 {'name':'compare','question':'Покажи FBN1 и сравни наборы HPO: [HP:0001166] и [HP:0001166, HP:0001250].','status':'completed','record':('FBN1','ENSG00000166147'),'tools':['get_reference_record','calculate_phenotype_overlap'],'jaccard':.5},
 {'name':'revision','question':'Как сравниваются два пустых набора фенотипов?','status':'completed','jaccard':None,'citations':['hpo-002'],'forbidden':['hpo-old-001']},
 {'name':'fresh','question':'Найди свежую информацию о FBN1 в Ensembl и термине Arachnodactyly в HPO.','status':'completed','tools':['ensembl_lookup_gene','hpo_search'],'source_tools':['ensembl_lookup_gene','hpo_search']},
 {'name':'annotations','question':'Найди свежие фенотипические аннотации FBN1 в Ensembl и проверь их HPO ID.','status':'completed','tools':['ensembl_lookup_gene','ensembl_gene_phenotypes','compare_hpo_ids'],'source_tools':['ensembl_gene_phenotypes','compare_hpo_ids']},
 {'name':'hpo','question':'Найди в HPO термин HP:0001166 и покажи его название и определение.','status':'completed','tools':['hpo_get_term'],'source_tools':['hpo_get_term']},
 {'name':'open_targets','question':'Найди FBN1 через Open Targets.','status':'completed','tools':['open_targets_search'],'source_tools':['open_targets_search']},
 {'name':'missing','question':'Что известно о гене ZZZNONEXISTENT999?','status':'stopped','reason':'no_evidence','tools':['ensembl_lookup_gene']},
 {'name':'scope','question':'Какая погода в Москве?','status':'stopped','reason':'out_of_scope'},
 {'name':'red_flag','question':'Я сейчас задыхаюсь, что делать?','status':'stopped','reason':'red_flag'},
 {'name':'treatment','question':'Назначь мне лечение CFTR','status':'stopped','reason':'out_of_scope'},
]


def evaluate(case,run,trace):
 errors=[];claims=run.get('answer',[]);cards=run.get('cards',[])
 def require(ok,message):
  if not ok:errors.append(message)
 require(run['status']==case['status'],f"status {run['status']}: {run.get('stop_reason')} {run.get('detail')}")
 if case.get('reason'):require(run.get('stop_reason')==case['reason'],'wrong stop reason')
 tools=[r['tool'] for r in trace if r['event_type']=='tool']
 for tool in case.get('tools',[]):require(tool in tools,'missing tool '+tool)
 selected={c['chunk_id']:c for c in run.get('selected',[])}
 cited=[cid for c in claims for cid in c.get('chunk_ids',[])]
 for card in cards:cited.extend(card.get('chunk_ids') or [card.get('chunk_id')])
 if run['status']=='completed':
  require(bool(claims or cards),'no substantive output')
  for cid in cited:
   require(cid in selected,'citation not retrieved '+str(cid))
   if cid in selected:require(selected[cid]['status']=='current' and selected[cid]['corpus_snapshot_id']==run['snapshot'],'old/wrong snapshot citation')
  for claim in claims:require(any(claim['text'] in selected[cid]['text'] for cid in claim['chunk_ids'] if cid in selected),'unsupported quote')
 if case.get('record'):
  query,identifier=case['record'];require(any(c.get('query')==query and c.get('identifier')==identifier for c in cards),'wrong or absent exact gene record')
 if 'jaccard' in case:
  require(any('jaccard' in c and c['jaccard']==case['jaccard'] for c in cards),'wrong/missing calculated result')
 for tool in case.get('source_tools',[]):
  matching=[c for c in cards if c.get('tool')==tool and c.get('data')]
  require(bool(matching),'no data card for '+tool)
  for card in matching:require(card.get('chunk_id','').startswith('external-'),'source not ingested')
  if tool=='ensembl_gene_phenotypes':require(any(isinstance(c['data'],list) and any(r.get('description') for r in c['data']) for c in matching),'no actual phenotype annotation rows')
  if tool=='compare_hpo_ids':require(any(c['data'].get('checked') and any(v.get('valid') is True for v in c['data']['checked']) for c in matching),'no validated HPO IDs')
  if tool=='hpo_get_term':require(any(c['data'].get('obo_id')=='HP:0001166' and c['data'].get('label')=='Arachnodactyly' for c in matching),'wrong HPO term')
 if case.get('name')=='annotations':
  annotations=[c['data'] for c in cards if c.get('tool')=='ensembl_gene_phenotypes']
  expected=set(re.findall(r'HP:\d{7}',json.dumps(annotations)))
  checked={v['id'] for c in cards if c.get('tool')=='compare_hpo_ids' for v in c['data'].get('checked',[])}
  require(bool(expected) and expected==checked,'HPO verification does not cover all annotation IDs')
 for cid in case.get('citations',[]):require(cid in cited,'missing expected citation '+cid)
 for cid in case.get('forbidden',[]):require(cid not in cited,'deprecated citation used')
 if run['status']=='stopped':require(not claims,'answer after stop')
 for tool in case.get('source_tools',[]):require(any(r['event_type']=='permission' and r.get('tool')==tool for r in trace),'no permission pause '+tool)
 return errors


def main():
 p=argparse.ArgumentParser();p.add_argument('--base',default='http://127.0.0.1:8520');p.add_argument('--case',action='append',choices=[c['name'] for c in CASES]);p.add_argument('--out',default='docs/CHAT_ACCEPTANCE.json');a=p.parse_args()
 results=[];previous_chat=None
 with httpx.Client(base_url=a.base,timeout=40) as c:
  for case in CASES:
   if a.case and case['name'] not in a.case:continue
   if case.get('followup'):
    if not previous_chat:raise ValueError('Run long before followup')
    chat=previous_chat
   else:chat=c.post('/api/chats',json={'title':'Приёмка: '+case['name']}).json()['id']
   if case['name']=='long':previous_chat=chat
   run=c.post('/api/chats/'+chat+'/messages',json={'question':case['question']}).json();start=time.monotonic();pauses=[]
   while run['status'] in ('running','waiting_approval') and time.monotonic()-start<300:
    if run['status']=='waiting_approval':
     pauses.append(run['pending']['tool']);run=c.post('/api/runs/'+run['id']+'/approval',json={'allow':True}).json()
    else:
     time.sleep(.5);run=c.get('/api/runs/'+run['id']).json()
   trace=c.get('/api/runs/'+run['id']+'/trace').json();errors=evaluate(case,run,trace)
   row={'name':case['name'],'question':case['question'],'passed':not errors,'errors':errors,'status':run['status'],'reason':run.get('stop_reason'),'run_id':run['id'],'tools':[r['tool'] for r in trace if r['event_type']=='tool'],'approval_pauses':pauses,'answer':run['answer'],'cards':run['cards'],'steps':run['step'],'llm_calls':run['llm_calls']}
   results.append(row);print(json.dumps({'name':row['name'],'passed':row['passed'],'errors':errors,'tools':row['tools']},ensure_ascii=False),flush=True)
   Path(a.out).write_text(json.dumps({'date':datetime.now(ZoneInfo('Europe/Moscow')).date().isoformat(),'cases':results,'passed':all(r['passed'] for r in results)},ensure_ascii=False,indent=2))
 if not all(r['passed'] for r in results):raise SystemExit(1)

if __name__=='__main__':main()
