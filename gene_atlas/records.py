import json
import re
from .settings import ROOT
from .corpus import Corpus


def reference_record(entity_type, query, snapshot, corpus=None):
    corpus = corpus or Corpus()
    if snapshot != corpus.snapshot:
        raise ValueError('Snapshot mismatch; repeat retrieval')
    rows = json.loads((ROOT/'data/records.json').read_text())
    row = next((r for r in rows if r['entity_type']==entity_type and query.casefold() in [r['query'].casefold(),r['identifier'].casefold(),*[a.casefold() for a in r.get('aliases',[])]]), None)
    if row is None:
        return {'found':False, 'corpus_snapshot_id':snapshot}
    chunk = corpus.get(row['chunk_id'])
    return {**row,'found':True,'version':chunk['version'],'source_url':chunk['source_url'],'corpus_snapshot_id':snapshot}


def overlap(a, b, snapshot, corpus=None):
    corpus = corpus or Corpus()
    if snapshot != corpus.snapshot:
        raise ValueError('Snapshot mismatch')
    if any(not re.fullmatch(r'HP:\d{7}', v) for v in [*a,*b]):
        raise ValueError('Invalid HPO identifier')
    # Only verified local table IDs are accepted; no guessed codes.
    known = {r['identifier'] for r in json.loads((ROOT/'data/records.json').read_text()) if r['entity_type']=='hpo'}
    if not set(a+b) <= known:
        raise ValueError('HPO identifier absent from local reference table')
    left, right = set(a), set(b)
    return {'intersection':sorted(left&right),'union':sorted(left|right),'intersection_count':len(left&right),'union_count':len(left|right),'jaccard':len(left&right)/len(left|right) if left|right else None,'note':'Учебное сходство наборов, не вероятность диагноза','chunk_id':'hpo-002','version':'edu-2026.2','corpus_snapshot_id':snapshot}
