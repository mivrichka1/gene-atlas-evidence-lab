import json
import pytest
from gene_atlas.harness import Harness, Run
from gene_atlas.safety import Stop

@pytest.mark.asyncio
async def test_ask_has_no_side_effect_until_approved(tmp_path):
    h = Harness(tmp_path)
    touched=[]
    async def execute(a):
        touched.append(a)
        return {'ok':True}
    h.register('external', {'type':'object','properties':{},'additionalProperties':False}, execute, permission='ask', external=True)
    run=Run('chat', 'question', h)
    assert await h.call(run,'external',{}) is None
    assert run.status=='waiting_approval' and touched==[]
    h.approve(run, True)
    assert await h.call(run,'external',{}) == {'ok':True}
    assert len(touched)==1
    assert await h.call(run,'external',{}) is None  # one-use authorization
    assert len(touched)==1

@pytest.mark.asyncio
async def test_unknown_extra_fields_and_limits_stop(tmp_path):
    h=Harness(tmp_path)
    async def execute(a): return a
    h.register('known',{'type':'object','properties':{},'additionalProperties':False},execute,permission='allow')
    for name,args,reason in [('unknown',{},'unknown_tool'),('known',{'extra':1},'invalid_arguments')]:
        with pytest.raises(Stop,match=reason):
            await h.call(Run('c','q',h),name,args)
    run=Run('c','q',h);run.max_steps=1
    await h.call(run,'known',{})
    with pytest.raises(Stop,match='step_limit'):
        await h.call(run,'known',{})

@pytest.mark.asyncio
async def test_external_pii_never_written(tmp_path):
    h=Harness(tmp_path)
    async def execute(a): return {'text':'private@example.com'}
    h.register('source',{'type':'object','properties':{},'additionalProperties':False},execute,permission='allow',external=True)
    run=Run('c','q',h)
    with pytest.raises(Stop,match='external_text_rejected'):
        await h.call(run,'source',{})
    assert 'private@example.com' not in (tmp_path/f'{run.id}.jsonl').read_text()


@pytest.mark.asyncio
async def test_tool_timeout_has_a_specific_stop_reason(tmp_path):
    import asyncio
    h=Harness(tmp_path);h.limits['tool_seconds']=.001
    async def slow(args):await asyncio.sleep(1)
    h.register('slow',{'type':'object','additionalProperties':False},slow,permission='allow')
    run=Run('c','q',h)
    with pytest.raises(Stop,match='tool_timeout'):
        await h.call(run,'slow',{})
    assert h.trace(run.id)[-1]['result']['error_type']=='TimeoutError'
