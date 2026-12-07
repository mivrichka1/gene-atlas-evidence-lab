import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from .settings import ROOT, MODEL
from .service import Service
from .harness import Run
from .safety import Stop, clean

service=Service()
@asynccontextmanager
async def lifespan(app):
    yield
    for task in list(service.tasks):task.cancel()
    if service.tasks:
        import asyncio
        await asyncio.gather(*service.tasks,return_exceptions=True)

app=FastAPI(title='Gene Atlas Evidence Lab',lifespan=lifespan)
class Strict(BaseModel):model_config=ConfigDict(extra='forbid')
class ChatIn(Strict):title:str='Новый диалог'
class MessageIn(Strict):
    question:str=Field(min_length=1,max_length=3000)
    top_k:int=Field(default=6,ge=1,le=20)
    threshold:float=Field(default=.82,ge=0,le=1)
class ApprovalIn(Strict):allow:bool
class ToolIn(Strict):
    tool:str
    arguments:dict

@app.get('/api/health')
def health():
    return {'status':'ok','model':MODEL,'router_configured':bool(os.getenv('ROUTERAI_API_KEY')),'embedding_ready':(ROOT/'runtime/models/e5/onnx/model_quantized.onnx').exists() or bool(os.getenv('ATLAS_MODEL_DIR')),'snapshot':service.corpus.snapshot,'index_snapshot':service.rag.indexed,'network_mcp':os.getenv('ATLAS_NETWORK_MCP','http://127.0.0.1:8001/mcp')}
@app.get('/api/chats')
def chats():return service.store.chats()
@app.post('/api/chats')
def create_chat(body:ChatIn):return service.store.create_chat(body.title[:100])
@app.get('/api/chats/{chat_id}')
def chat(chat_id:str):return {'id':chat_id,'runs':service.store.history(chat_id)}
def message(chat_id:str,body:MessageIn):
    if chat_id not in {c['id'] for c in service.store.chats()}:raise HTTPException(404,'Диалог не найден')
    run=Run(chat_id,body.question,service.h,max_steps=service.h.limits['max_steps'])
    run.outputs.update(top_k=body.top_k,threshold=body.threshold);service.runs[run.id]=run;service.store.save(run)
    # Scheduling is done on the event loop by the async endpoint below.
    return run
@app.post('/api/chats/{chat_id}/messages')
async def submit(chat_id:str,body:MessageIn):
    run=message(chat_id,body);service.schedule(run);return clean(run.public())

def get_run(run_id):
    if len(run_id)!=32 or not all(c in '0123456789abcdef' for c in run_id):raise HTTPException(404,'Запуск не найден')
    run=service.restore(run_id)
    if not run:raise HTTPException(404,'Запуск не найден')
    return run
@app.get('/api/runs/{run_id}')
async def run_state(run_id:str):return clean(get_run(run_id).public())
@app.post('/api/runs/{run_id}/approval')
async def approval(run_id:str,body:ApprovalIn):
    run=get_run(run_id)
    try:service.h.approve(run,body.allow)
    except Stop as exc:
        if exc.reason=='invalid_approval':raise HTTPException(409,'Действие уже обработано или не ожидает разрешения.')
        service.h.stop(run,exc)
    service.store.save(run)
    if run.status=='running':service.schedule(run)
    return clean(run.public())
@app.get('/api/runs/{run_id}/trace')
def trace(run_id:str):get_run(run_id);return service.h.trace(run_id)
@app.get('/api/runs/{run_id}/export')
def export(run_id:str):
    get_run(run_id)
    import json
    return Response('\n'.join(json.dumps(r,ensure_ascii=False) for r in service.h.trace(run_id))+'\n',media_type='application/x-ndjson',headers={'Content-Disposition':'attachment; filename=trace.jsonl'})
@app.get('/api/tools')
def tools():return [{k:v for k,v in t.items() if k!='execute'} for t in service.h.registry.values()]
@app.post('/api/tools/call')
async def tool_call(body:ToolIn):
    run=Run('manual','Ручной вызов',service.h);run.plan={'manual':body.model_dump()};run.snapshot=service.corpus.snapshot;service.runs[run.id]=run
    await service.advance(run);return clean(run.public())
@app.get('/api/skills')
def skills():return service.skills.catalog()
@app.get('/api/skills/{name}')
def skill(name:str):
    try:return service.skills.read(name)
    except ValueError:raise HTTPException(404,'Skill не найден')
async def manual_rag(name,args):
    run=Run('rag','Ручная проверка RAG',service.h,max_steps=service.h.limits['max_steps'])
    run.plan={'manual':{'tool':name,'arguments':args}};run.snapshot=service.corpus.snapshot;service.runs[run.id]=run
    await service.advance(run)
    if run.status=='waiting_approval':return clean(run.public())
    if run.status=='stopped':
        raise HTTPException(403 if run.stop_reason=='permission_denied' else 503,run.stop_reason+': '+run.detail)
    return {**run.outputs['manual_result'],'run_id':run.id}

@app.post('/api/rag/search')
async def rag_search(body:MessageIn):
    return await manual_rag('search',{'query':body.question,'top_k':body.top_k,'threshold':body.threshold})

@app.post('/api/rag/build')
async def build():return await manual_rag('build_index',{})
@app.get('/api/chunks/{chunk_id}')
def chunk(chunk_id:str):
    value=service.corpus.get(chunk_id)
    if not value:raise HTTPException(404,'Фрагмент не найден')
    return value

assets=ROOT/'frontend/dist/assets'
if assets.exists():app.mount('/assets',StaticFiles(directory=assets),name='assets')
@app.get('/')
def index():
    p=ROOT/'frontend/dist/index.html'
    if not p.exists():raise HTTPException(503,'Сначала соберите frontend: npm --prefix frontend run build')
    return FileResponse(p,headers={"Cache-Control":"no-store"})
