import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamablehttp_client
from .settings import ROOT, RUNTIME
from .safety import clean, guard_text

def open_targets_args(schema,query):
    from jsonschema import validate
    properties=schema.get('properties',{})
    if 'query_strings' in properties:args={'query_strings':[query]}
    elif 'query' in properties:args={'query':query}
    else:raise ValueError('Unsupported Open Targets query schema')
    validate(args,schema)
    return args

def unpack_content(content):
    values=[]
    for block in content:
        if block.get('type')!='text':continue
        try:values.append(json.loads(block['text']))
        except ValueError:values.append(block['text'])
    return values[0] if len(values)==1 else values

def normalize_tool_data(name,data):
    if name in ('hpo_search','ensembl_gene_phenotypes'):
        if isinstance(data,dict) and set(data)=={'result'}:data=data['result']
        return data if isinstance(data,list) else [data] if data else []
    return data

class Capture:
    def __init__(self,stream,events,direction):self.stream,self.events,self.direction=stream,events,direction
    def __getattr__(self,key):return getattr(self.stream,key)
    async def __aenter__(self):
        await self.stream.__aenter__();return self
    async def __aexit__(self,*args):return await self.stream.__aexit__(*args)
    def record(self,item):
        if hasattr(item,'message'):
            self.events.append({'direction':self.direction,'packet':clean(item.message.model_dump(mode='json',by_alias=True,exclude_none=True))})
    async def send(self,item):self.record(item);await self.stream.send(item)
    def __aiter__(self):return self
    async def __anext__(self):
        item=await self.stream.__anext__();self.record(item);return item
    async def receive(self):
        item=await self.stream.receive();self.record(item);return item

class MCPGateway:
    @asynccontextmanager
    async def transport(self,source):
        if source=='stdio':
            env={'ATLAS_DATA_DIR':str(RUNTIME),'PYTHONPATH':str(ROOT)}
            params=StdioServerParameters(command=sys.executable,args=['-m','gene_atlas.mcp_server'],cwd=str(ROOT),env=env)
            with open(os.devnull,'w') as errlog:
                async with stdio_client(params,errlog=errlog) as streams:yield streams
        else:
            url=os.getenv('ATLAS_NETWORK_MCP','http://127.0.0.1:8001/mcp') if source=='network' else 'https://mcp.platform.opentargets.org/mcp'
            async with streamablehttp_client(url,timeout=15,sse_read_timeout=55) as streams:yield streams[:2]

    async def request(self,source,method,params):
        events=[]
        async with asyncio.timeout(58):
            async with self.transport(source) as (read,write):
                async with ClientSession(Capture(read,events,'in'),Capture(write,events,'out')) as session:
                    await session.initialize()
                    if method=='tools/list':result=await session.list_tools()
                    else:result=await session.call_tool(params['name'],params.get('arguments',{}))
                    result=result.model_dump(mode='json',by_alias=True,exclude_none=True)
        if result.get('isError'):raise ValueError('MCP tool returned error')
        data=result.get('structuredContent')
        if data is None and method=='tools/call':
            content=result.get('content',[])
            data=unpack_content(content)
        if method=='tools/call':data=normalize_tool_data(params['name'],data)
        if source!='stdio':guard_text(data if method=='tools/call' else result)
        return {'result':result,'data':data,'rpc':events,'source':source}
