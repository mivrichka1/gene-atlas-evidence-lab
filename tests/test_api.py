import time
from fastapi.testclient import TestClient
from gene_atlas.app import app


def test_api_history_stop_and_unknown_tool():
    with TestClient(app) as client:
        chat=client.post('/api/chats',json={}).json()
        run=client.post(f"/api/chats/{chat['id']}/messages",json={'question':'Назначь мне лечение CFTR'}).json()
        for _ in range(100):
            value=client.get('/api/runs/'+run['id']).json()
            if value['status']!='running':break
            time.sleep(.02)
        assert value['status']=='stopped' and value['stop_reason']=='out_of_scope'
        assert value['answer']==[]
        assert client.get('/api/chats/'+chat['id']).json()['runs'][0]['id']==run['id']
        trace=client.get('/api/runs/'+run['id']+'/trace').json()
        assert trace[-1]['event_type']=='stop'
        run=client.post('/api/tools/call',json={'tool':'invented','arguments':{}}).json()
        assert run['stop_reason']=='unknown_tool'
        assert client.get('/api/skills').status_code==200


def test_duplicate_approval_does_not_stop_active_run():
    from gene_atlas.app import service
    from gene_atlas.harness import Run
    run=Run('test','CFTR',service.h);service.runs[run.id]=run
    with TestClient(app) as client:
        response=client.post('/api/runs/'+run.id+'/approval',json={'allow':True})
        assert response.status_code==409
        assert run.status=='running'


def test_entry_page_is_not_cached_across_docker_rebuilds(tmp_path,monkeypatch):
    from importlib import import_module
    root=tmp_path/'frontend/dist';root.mkdir(parents=True);(root/'index.html').write_text('<html>test entry</html>')
    monkeypatch.setattr(import_module('gene_atlas.app'),'ROOT',tmp_path)
    with TestClient(app) as client:
        response=client.get('/')
        assert response.status_code==200
        assert response.headers.get('cache-control')=='no-store'


def test_manual_rag_search_respects_registry_permission():
    from gene_atlas.app import service
    old=service.h.registry['search']['permission']
    service.h.registry['search']['permission']='deny'
    try:
        with TestClient(app) as client:
            response=client.post('/api/rag/search',json={'question':'CFTR'})
            assert response.status_code==403
            assert 'permission_denied' in response.text
    finally:service.h.registry['search']['permission']=old
