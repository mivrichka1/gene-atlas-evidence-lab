import pytest
from gene_atlas.corpus import Corpus
from gene_atlas.rag import Rag

class FixedEncoder:
    def embed(self,texts,query=False):
        # External embedding service substituted; Qdrant and selection remain real.
        for text in texts:
            yield [1.,0.,0.] if 'FBN1' in text else [0.,1.,0.]

def test_qdrant_search_and_idempotent_build(tmp_path):
    corpus=Corpus(tmp_path/'corpus')
    rag=Rag(corpus,path=tmp_path/'qdrant',encoder=FixedEncoder())
    first=rag.build_index();second=rag.build_index()
    assert first['count']==second['count']==7
    found=rag.search('FBN1',top_k=3,threshold=0.9)
    assert found['selected'][0]['chunk_id']=='genes-001'
    assert len(found['selected'])==1
    assert rag.search('FBN1',threshold=0.95)['selected'][0]['chunk_id']=='genes-001'
    rag.client.close()


def test_rebuild_recovers_incomplete_collection(tmp_path):
    from qdrant_client import models
    corpus=Corpus(tmp_path/'corpus');rag=Rag(corpus,path=tmp_path/'qdrant',encoder=FixedEncoder())
    rag.client.create_collection('atlas_'+corpus.snapshot,vectors_config=models.VectorParams(size=3,distance=models.Distance.COSINE))
    assert rag.build_index()['count']==7
    rag.client.close()


def test_source_update_reuses_vectors_and_recovers_cache_after_restart(tmp_path):
    class CountingEncoder(FixedEncoder):
        def __init__(self):self.encoded=[]
        def embed(self,texts,query=False):
            if not query:self.encoded.extend(texts)
            yield from super().embed(texts,query=query)
    corpus=Corpus(tmp_path/'corpus');encoder=CountingEncoder()
    rag=Rag(corpus,path=tmp_path/'qdrant',encoder=encoder)
    rag.build_index();assert len(encoder.encoded)==7
    corpus.add_external('test',{'id':'one','text':'New FBN1 evidence'},'https://example.org')
    rag.build_index()
    assert len(encoder.encoded)==8  # seven old texts must not be encoded again
    rag.client.close()
    corpus.add_external('test',{'id':'two','text':'Other CFTR evidence'},'https://example.org')
    restored=CountingEncoder();rag=Rag(corpus,path=tmp_path/'qdrant',encoder=restored)
    assert rag.build_index()['count']==9
    assert len(restored.encoded)==1  # recover eight existing vectors from Qdrant
    assert any(c['section']=='Запись test' for c in rag.search('FBN1',top_k=20,threshold=.9)['selected'])
    rag.client.close()
