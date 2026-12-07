from scripts.chat_acceptance import evaluate


def test_completed_receipt_without_expected_source_data_fails_acceptance():
    run={'status':'completed','stop_reason':None,'detail':'','answer':[],'cards':[],'selected':[],'snapshot':'s'}
    errors=evaluate({'status':'completed','source_tools':['ensembl_gene_phenotypes'],'tools':['ensembl_gene_phenotypes']},run,[])
    assert 'no substantive output' in errors
    assert 'no actual phenotype annotation rows' in errors
    assert 'missing tool ensembl_gene_phenotypes' in errors


def test_wrong_numeric_result_fails_acceptance():
    run={'status':'completed','answer':[],'cards':[{'jaccard':.99,'chunk_id':'x'}],'selected':[],'snapshot':'s'}
    assert 'wrong/missing calculated result' in evaluate({'status':'completed','jaccard':.5},run,[])


def test_partial_hpo_verification_fails_even_with_a_valid_term():
    run={'status':'completed','answer':[], 'snapshot':'s','selected':[], 'cards':[
        {'tool':'ensembl_gene_phenotypes','data':[{'description':'fixture','ontology_accessions':['HP:0001166','HP:0001250']}]},
        {'tool':'compare_hpo_ids','data':{'checked':[{'id':'HP:0001166','valid':True}]}}
    ]}
    errors=evaluate({'name':'annotations','status':'completed','source_tools':['compare_hpo_ids']},run,[])
    assert 'HPO verification does not cover all annotation IDs' in errors
