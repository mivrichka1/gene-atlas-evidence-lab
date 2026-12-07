"""Versioned evidence: structured source records stay atomic and auditable."""
import hashlib
import json
import re
import threading
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from .settings import ROOT, RUNTIME
from .safety import Stop, guard_text


def content_hash(text):return hashlib.sha256(text.encode()).hexdigest()


def atomic_json(target,value):
    # Each MCP process needs its own temporary file, even for the same snapshot.
    # Readers see complete JSON and concurrent publishers cannot remove each
    # other's pending file when replacing the shared destination.
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=target.parent,
                                     prefix=target.stem+'-',suffix='.tmp',delete=False) as handle:
        temporary=Path(handle.name)
        try:json.dump(value,handle,ensure_ascii=False)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:temporary.replace(target)
    finally:temporary.unlink(missing_ok=True)



def source_records(value):
    """Split collections by complete rows, never by arbitrary JSON characters."""
    if isinstance(value,list):return value
    if isinstance(value,dict):
        for key in ('checked','hits','results','result'):
            if isinstance(value.get(key),list):
                common={k:v for k,v in value.items() if k!=key}
                return [{**common,key:[row]} for row in value[key]]
    return [value]


def entity_key(source,url,row):
    if not isinstance(row,dict):return None
    identity=row.get('obo_id') or row.get('id')
    if not identity and row.get('Gene'):
        identity=[row['Gene'],row.get('source'),row.get('description'),row.get('attributes',{}).get('external_id')]
    if not identity and isinstance(row.get('checked'),list) and len(row['checked'])==1:
        identity=['checked',row['checked'][0].get('id')]
    if not identity and len(row)==1 and isinstance(next(iter(row.values())),list):
        identity=['query',next(iter(row))]
    return json.dumps([source,url,identity],sort_keys=True,ensure_ascii=False) if identity else None


class Corpus:
    def __init__(self,directory=None):
        self.directory=Path(directory or RUNTIME/'corpus');self.directory.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock();self.chunks=[]
        for doc in json.loads((ROOT/'data/manifest.json').read_text()):
            sections=re.split(r'^## ',(ROOT/'data/documents'/doc['file']).read_text(),flags=re.M)[1:]
            for i,section in enumerate(sections,1):
                text=section.strip()
                self.chunks.append({**doc,'chunk_id':f"{doc['document_id']}-{i:03d}",'text':text,'section':section.splitlines()[0],'retrieved_at':'2026-12-04','content_hash':content_hash(text)})
        for path in sorted(self.directory.glob('external-*.json')):
            chunk=json.loads(path.read_text())
            # Older persisted material is checked before it can become context.
            # Unsafe legacy data is quarantined logically (never loaded/logged).
            try:guard_text(chunk)
            except Stop:continue
            try:
                row=json.loads(chunk['text'])
            except ValueError:row=None
            if isinstance(row,dict) and 'source_receipt' in row:
                chunk={**chunk,'status':'deprecated','exclusion_reason':'Старая техническая квитанция, не предметное доказательство'}
            self.chunks.append({**chunk,'content_hash':content_hash(chunk['text']),'entity_key':chunk.get('entity_key') or entity_key(chunk['source_name'],chunk['source_url'],row)})
        self._publish()

    def _publish(self):
        raw=json.dumps([{k:v for k,v in c.items() if k!='corpus_snapshot_id'} for c in sorted(self.chunks,key=lambda c:c['chunk_id'])],sort_keys=True,ensure_ascii=False)
        self.snapshot=hashlib.sha256((raw+(ROOT/'data/records.json').read_text()).encode()).hexdigest()[:16]
        self.chunks=[{**c,'corpus_snapshot_id':self.snapshot} for c in self.chunks]
        target=self.directory/f'snapshot-{self.snapshot}.json'
        atomic_json(target,self.chunks)

    def add_external(self,source,value,url):
        guard_text(value)
        # Include source identity to avoid assigning another source's provenance
        # to a byte-identical response. Canonical serialization is order stable.
        canonical=json.dumps([source,url,value],sort_keys=True,ensure_ascii=False)
        digest=hashlib.sha256(canonical.encode()).hexdigest()[:16]
        with self.lock:
            for i,row in enumerate(source_records(value)):
                cid=f'external-{digest}-{i}'
                key=entity_key(source,url,row)
                for previous in self.chunks:
                    if key and previous.get('entity_key')==key and previous['chunk_id']!=cid and previous['status']=='current':
                        previous.update(status='deprecated',superseded_by=cid)
                        atomic_json(self.directory/(previous['chunk_id']+'.json'),previous)
                existing=self.get(cid)
                if existing:
                    if existing['status']!='current':
                        existing.update(status='current');existing.pop('superseded_by',None)
                        atomic_json(self.directory/(cid+'.json'),existing)
                    continue
                text=json.dumps(row,ensure_ascii=False,sort_keys=True)
                chunk={'chunk_id':cid,'document_id':f'external-{digest}','text':text,'source_name':source,'source_url':url,'version':digest,'status':'current','retrieved_at':datetime.now(timezone.utc).isoformat(),'section':'Запись '+source,'content_hash':content_hash(text),'entity_key':key}
                atomic_json(self.directory/f'{cid}.json',chunk)
                self.chunks.append(chunk)
            self._publish()
        return {'snapshot':self.snapshot,'chunk_ids':[c['chunk_id'] for c in self.chunks if c['chunk_id'].startswith('external-'+digest+'-')]}

    def get(self,chunk_id):return next((c for c in self.chunks if c['chunk_id']==chunk_id),None)


def check_citations(claims,selected,snapshot):
    allowed={c['chunk_id'] for c in selected if c['status']=='current' and c['corpus_snapshot_id']==snapshot}
    if not claims:raise Stop('citation_failed','Нет подтверждённых утверждений.')
    for claim in claims:
        ids=claim.get('chunk_ids',[])
        if not ids or not set(ids)<=allowed:raise Stop('citation_failed','Ссылка отсутствует в актуальном контексте этого запуска.')
