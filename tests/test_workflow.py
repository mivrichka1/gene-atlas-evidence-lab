import pytest
from gene_atlas.workflow import validate_answer
from gene_atlas.corpus import Corpus
from gene_atlas.safety import Stop


def test_answer_requires_literal_supported_quote_and_rejects_numbers():
    corpus=Corpus();c=corpus.get('genes-002')
    text='CFTR — ген, продукт которого участвует в транспорте ионов через мембрану.'
    result=validate_answer({'claims':[{'text':text,'chunk_ids':['genes-002']}]},[c],corpus.snapshot)
    assert result[0]['text']==text
    with pytest.raises(Stop,match='unsupported_claim'):
        validate_answer({'claims':[{'text':'CFTR гарантирует здоровье','chunk_ids':['genes-002']}]},[c],corpus.snapshot)
    with pytest.raises(Stop):
        validate_answer({'claims':[{'text':'У человека 46 хромосом','chunk_ids':['genes-002']}]},[c],corpus.snapshot)


def test_source_not_found_is_not_transport_failure():
    from gene_atlas.network_mcp import normalize_gene_response
    assert normalize_gene_response({'error':'No valid lookup found for symbol'})=={'found':False}
    assert normalize_gene_response({'id':'ENSG00000166147','display_name':'FBN1'})['found'] is True


def test_fresh_answer_must_cite_fetched_evidence():
    corpus=Corpus();c=corpus.get('genes-002')
    with pytest.raises(Stop,match='unsupported_claim'):
        validate_answer({'claims':[{'text':'CFTR — ген, продукт которого участвует в транспорте ионов через мембрану.','chunk_ids':['genes-002']}]},[c],corpus.snapshot,require_external=True)


@pytest.mark.asyncio
@pytest.mark.parametrize('change',['snapshot','stop'])
async def test_no_publication_after_concurrent_snapshot_or_status_change(tmp_path,change):
    from gene_atlas.workflow import Workflow
    from gene_atlas.harness import Harness,Run
    corpus=Corpus(tmp_path/'corpus');h=Harness(tmp_path/'traces')
    run=Run('c','Что такое CFTR?',h);run.plan={'in_scope':True};run.snapshot=corpus.snapshot;run.selected=[corpus.get('genes-002')]
    class Model:
        async def json(self,r,role,*args):
            if role=='answer':return {'claims':[{'text':'CFTR — ген, продукт которого участвует в транспорте ионов через мембрану.','chunk_ids':['genes-002']}]}
            if change=='snapshot':corpus.add_external('test',{'text':'New source'},'https://example.org')
            else:h.stop(r,Stop('permission_denied','Cancelled'))
            return {'supported':True}
    await Workflow(corpus,None,h,Model()).advance(run)
    assert run.status=='stopped'
    assert run.answer==[]
    assert not any(t['event_type']=='completed' for t in h.trace(run.id))


def test_source_receipt_is_rejected_as_an_answer(tmp_path):
    corpus=Corpus(tmp_path)
    receipt='Источник Ensembl вернул справочные данные по запросу.'
    ingested=corpus.add_external('Ensembl',{'source_receipt':receipt},'https://rest.ensembl.org/')
    chunk=corpus.get(ingested['chunk_ids'][0])
    with pytest.raises(Stop,match='unsupported_claim'):
        validate_answer({'claims':[{'text':receipt,'chunk_ids':ingested['chunk_ids']}]},[chunk],corpus.snapshot,require_external=True)
