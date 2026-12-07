"""CPU E5 ONNX embeddings, mean pooling and cosine retrieval in Qdrant."""
import os
import threading
import uuid
from pathlib import Path
import numpy as np
from qdrant_client import QdrantClient, models
from .settings import RUNTIME
from .corpus import content_hash

class Encoder:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        directory=Path(os.getenv('ATLAS_MODEL_DIR',RUNTIME/'models/e5'))
        if not (directory/'onnx/model_quantized.onnx').exists():
            raise RuntimeError('Модель отсутствует. Выполните scripts/download_model.py.')
        options=ort.SessionOptions();options.intra_op_num_threads=2
        self.session=ort.InferenceSession(str(directory/'onnx/model_quantized.onnx'),sess_options=options,providers=['CPUExecutionProvider'])
        self.session.disable_telemetry_events() if hasattr(self.session,'disable_telemetry_events') else None
        self.tokenizer=Tokenizer.from_file(str(directory/'tokenizer.json'))
        self.tokenizer.enable_truncation(max_length=512);self.tokenizer.enable_padding()

    def embed(self,texts,query=False):
        prefix='query: ' if query else 'passage: '
        for start in range(0,len(texts),16):
            encoded=self.tokenizer.encode_batch([prefix+t for t in texts[start:start+16]])
            ids=np.array([e.ids for e in encoded],dtype=np.int64)
            mask=np.array([e.attention_mask for e in encoded],dtype=np.int64)
            values={'input_ids':ids,'attention_mask':mask,'token_type_ids':np.zeros_like(ids)}
            output=self.session.run(None,{i.name:values[i.name] for i in self.session.get_inputs()})[0]
            pooled=(output*mask[:,:,None]).sum(axis=1)/np.maximum(mask.sum(axis=1,keepdims=True),1)
            pooled/=np.maximum(np.linalg.norm(pooled,axis=1,keepdims=True),1e-12)
            yield from pooled.tolist()

class Rag:
    def __init__(self,corpus,path=None,encoder=None):
        self.corpus=corpus;self.encoder=encoder;self.lock=threading.RLock()
        url=os.getenv('QDRANT_URL')
        self.client=QdrantClient(path=str(path)) if path else QdrantClient(url=url) if url else QdrantClient(path=str(RUNTIME/'qdrant'))
        self.indexed=None;self.vectors={};self.cache_loaded=False

    def restore_vectors(self):
        if self.cache_loaded:return
        # All atlas collections use the same pinned E5 encoder. Restore the
        # largest prior snapshot so a source update only embeds changed texts.
        names=[c.name for c in self.client.get_collections().collections if c.name.startswith('atlas_')]
        if names:
            name=max(names,key=lambda n:self.client.get_collection(n).points_count or 0)
            offset=None
            while True:
                points,offset=self.client.scroll(name,limit=256,offset=offset,with_payload=['content_hash'],with_vectors=True)
                for point in points:
                    digest=(point.payload or {}).get('content_hash')
                    if digest and isinstance(point.vector,list):self.vectors[digest]=point.vector
                if offset is None:break
        self.cache_loaded=True

    def build_index(self):
        with self.lock,self.corpus.lock:
            if self.encoder is None:self.encoder=Encoder()
            name='atlas_'+self.corpus.snapshot
            exists=self.client.collection_exists(name)
            self.restore_vectors()
            embedded=0
            if not exists or self.client.count(name,exact=True).count!=len(self.corpus.chunks):
                missing={content_hash(c['text']):c['text'] for c in self.corpus.chunks if content_hash(c['text']) not in self.vectors}
                values=list(self.encoder.embed(list(missing.values()))) if missing else []
                if len(values)!=len(missing):raise RuntimeError('Incomplete embeddings')
                self.vectors.update(zip(missing,values));embedded=len(missing)
                vectors=[self.vectors[content_hash(c['text'])] for c in self.corpus.chunks]
                if not exists:self.client.create_collection(name,vectors_config=models.VectorParams(size=len(vectors[0]),distance=models.Distance.COSINE))
                self.client.upsert(name,[models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL,c['chunk_id'])),vector=v,payload=c) for c,v in zip(self.corpus.chunks,vectors)])
            count=self.client.count(name,exact=True).count
            if count!=len(self.corpus.chunks):raise RuntimeError('Incomplete index')
            self.indexed=self.corpus.snapshot
            return {'snapshot':self.indexed,'count':count,'model':'Xenova/multilingual-e5-small ONNX int8','embedded':embedded}

    def search(self,query,top_k=6,threshold=0.72):
        with self.lock,self.corpus.lock:
            self.build_index()
            vector=next(iter(self.encoder.embed([query],query=True)))
            hits=self.client.query_points('atlas_'+self.corpus.snapshot,query=vector,limit=top_k,score_threshold=threshold).points
            found=[{**h.payload,'score':h.score} for h in hits]
            selected=[c for c in found if c['status']=='current']
            return {'found':found,'selected':selected,'snapshot':self.corpus.snapshot,'top_k':top_k,'threshold':threshold}
