import asyncio
from .corpus import Corpus
from .rag import Rag
from .harness import Harness, Run
from .mcp_client import MCPGateway, open_targets_args
from .skills import Skills
from .llm import Router
from .store import Store
from .workflow import Workflow
from .safety import Stop

S={'type':'string','minLength':1,'maxLength':200}
IDS={'type':'array','items':{'type':'string','pattern':r'^HP:\d{7}$'},'maxItems':100}
def schema(properties,required=None):return {'type':'object','properties':properties,'required':list(properties) if required is None else required,'additionalProperties':False}

def search_schema():
    return schema({'query':{'type':'string','minLength':1,'maxLength':3000},'top_k':{'type':'integer','minimum':1,'maximum':20},'threshold':{'type':'number','minimum':0,'maximum':1}})

def conversation_context(records,current):
    # Rejected attacks/personal input remain visible (sanitized) in UI history,
    # but must not poison the next legitimate model request.
    return [{'question':r['question'],'status':r['status'],'answer':r['answer'],
             'cards':[{k:v for k,v in c.items() if k in ('entity_type','query','identifier','name','tool','source','chunk_id')} for c in r['cards']],
             'plan':{k:r.get('plan',{}).get(k) for k in ('gene','hpo_query')}}
            for r in records if r['id']!=current.id and r.get('created_at',0)<current.created_at and r['status']=='completed']


class Service:
    def __init__(self):
        self.corpus=Corpus();self.rag=Rag(self.corpus);self.h=Harness();self.store=Store();self.skills=Skills();self.gateway=MCPGateway();self.router=Router(self.h)
        self.workflow=Workflow(self.corpus,self.rag,self.h,self.router);self.runs={};self.tasks=set();self.locks={}
        self.register()

    def register(self):
        async def search(a):return await asyncio.to_thread(self.rag.search,**a)
        self.h.register('search',search_schema(),search)
        async def build(a):return await asyncio.to_thread(self.rag.build_index)
        self.h.register('build_index',schema({}),build)
        definitions={
            'get_reference_record':('stdio',schema({'entity_type':{'type':'string','enum':['gene','hpo']},'query':S,'snapshot':S})),
            'calculate_phenotype_overlap':('stdio',schema({'a':IDS,'b':IDS,'snapshot':S})),
            'ensembl_lookup_gene':('network',schema({'query':S})),
            'ensembl_gene_phenotypes':('network',schema({'ensembl_id':{'type':'string','pattern':r'^ENSG\d{11}$'}})),
            'hpo_get_term':('network',schema({'hpo_id':{'type':'string','pattern':r'^HP:\d{7}$'}})),
            'hpo_search':('network',schema({'query':S})),
            'compare_hpo_ids':('network',schema({'hpo_ids':{**IDS,'maxItems':50}})),
            'open_targets_search':('external',schema({'query':S})),
        }
        for name,(source,definition) in definitions.items():
            async def execute(a,name=name,source=source):
                if source=='external':
                    listing=await self.gateway.request(source,'tools/list',{})
                    tool=next((t for t in listing['result']['tools'] if t['name']=='search_entities'),None)
                    if not tool:raise ValueError('Expected external search tool not available')
                    args=open_targets_args(tool['inputSchema'],a['query'])
                    result=await self.gateway.request(source,'tools/call',{'name':tool['name'],'arguments':args})
                    result['rpc']=listing['rpc']+result['rpc'];return result
                return await self.gateway.request(source,'tools/call',{'name':name,'arguments':a})
            self.h.register(name,definition,execute,external=source!='stdio',source=source)
        async def scan(a):return self.skills.scan()
        async def catalog(a):return self.skills.catalog()
        async def read(a):return self.skills.read(a['name'])
        async def script(a):return await self.skills.run(a['name'],a['script'],a['data'])
        self.h.register('scan',schema({}),scan);self.h.register('catalog',schema({}),catalog)
        self.h.register('read_skill',schema({'name':S}),read)
        data={'oneOf':[schema({'query':S}),schema({'ids':IDS})]}
        self.h.register('run_script',schema({'name':S,'script':S,'data':data}),script)

    def schedule(self,run):
        task=asyncio.create_task(self.advance(run));self.tasks.add(task);task.add_done_callback(self.tasks.discard)
    async def advance(self,run):
        lock=self.locks.setdefault(run.id,asyncio.Lock())
        async with lock:
            if run.plan.get('manual'):
                try:
                    run.agent='manual'
                    value=await self.h.call(run,run.plan['manual']['tool'],run.plan['manual']['arguments'])
                    if run.status!='waiting_approval':
                        run.outputs['manual_result']=value;run.status='completed';self.h.log(run,'completed',result={'manual':True})
                except Stop as exc:self.h.stop(run,exc)
            else:
                history=conversation_context(self.store.history(run.chat_id),run)
                await self.workflow.advance(run,history)
            self.store.save(run)

    def restore(self,run_id):
        if run_id in self.runs:return self.runs[run_id]
        data=self.store.get(run_id)
        if not data:return None
        run=Run(data['chat_id'],data['question'],self.h)
        for key,value in data.items():setattr(run,key,value)
        if run.status=='running':self.h.stop(run,Stop('interrupted','Процесс был перезапущен; создайте новый запрос.'))
        self.runs[run_id]=run
        return run
