import pytest
from gene_atlas.corpus import Corpus
from gene_atlas.mcp_client import MCPGateway
from gene_atlas.skills import Skills

@pytest.mark.asyncio
async def test_real_stdio_session_lists_and_calls_both_tools():
    g=MCPGateway()
    listing=await g.request('stdio','tools/list',{})
    assert {t['name'] for t in listing['result']['tools']}=={'get_reference_record','calculate_phenotype_overlap'}
    snapshot=Corpus().snapshot
    reply=await g.request('stdio','tools/call',{'name':'get_reference_record','arguments':{'entity_type':'gene','query':'FBN1','snapshot':snapshot}})
    assert reply['data']['identifier']=='ENSG00000166147'
    assert any(e['packet'].get('method')=='tools/call' for e in reply['rpc'])
    reply=await g.request('stdio','tools/call',{'name':'calculate_phenotype_overlap','arguments':{'a':['HP:0001166'],'b':['HP:0001166','HP:0001250'],'snapshot':snapshot}})
    assert reply['data']['jaccard']==0.5

@pytest.mark.asyncio
async def test_skill_discovery_validation_and_script_boundaries():
    s=Skills()
    assert len(s.catalog())==2
    text=s.read('phenotype-overlap')
    assert text['name']=='phenotype-overlap'
    result=await s.run('phenotype-overlap','validate_hpo_set.py',{'ids':['HP:0001166','HP:0001166']})
    assert result['ids']==['HP:0001166']
    with pytest.raises(ValueError):
        await s.run('phenotype-overlap','../../gene_atlas/settings.py',{})


def test_open_targets_adapter_uses_discovered_required_parameter():
    from gene_atlas.mcp_client import open_targets_args, unpack_content
    schema={'type':'object','properties':{'query_strings':{'type':'array','items':{'type':'string'}}},'required':['query_strings']}
    assert open_targets_args(schema,'FBN1')=={'query_strings':['FBN1']}
    assert unpack_content([{'type':'text','text':'{"id":"a"}'},{'type':'text','text':'{"id":"b"}'}])==[{'id':'a'},{'id':'b'}]


@pytest.mark.asyncio
async def test_skill_scripts_directory_cannot_escape_through_symlink(tmp_path):
    s=Skills();s.root=tmp_path/'skills';skill=s.root/'demo';skill.mkdir(parents=True)
    (skill/'SKILL.md').write_text('---\nname: demo\ndescription: test\n---\nInstructions')
    outside=tmp_path/'outside';outside.mkdir();(outside/'safe.py').write_text('print("{}")')
    (skill/'scripts').symlink_to(outside,target_is_directory=True)
    with pytest.raises(ValueError):
        await s.run('demo','safe.py',{})
