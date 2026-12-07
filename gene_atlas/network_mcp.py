"""Network MCP exposing the two original reference sources, no arbitrary URLs."""
import re
import asyncio
from urllib.parse import quote
import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from .safety import guard_text

mcp=FastMCP('gene-atlas-sources',host='0.0.0.0',port=8001,log_level='ERROR',stateless_http=True,json_response=True,transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,allowed_hosts=['mcp-network:*','127.0.0.1:*','localhost:*']))

async def fetch_json(client,url,missing=None):
    # Retry only transient transport/5xx/429 failures; absence is distinct.
    for attempt in range(3):
        try:
            response=await client.get(url)
            if response.status_code in (400,404) and missing is not None:return missing
            if response.status_code==429 or response.status_code>=500:
                if attempt<2:
                    await asyncio.sleep(.25*(attempt+1));continue
            response.raise_for_status()
            if len(response.content)>250_000:raise ValueError('Source response too large')
            data=response.json();guard_text(data);return data
        except httpx.TransportError:
            if attempt==2:raise
            await asyncio.sleep(.25*(attempt+1))

async def get(url,allow_missing=False):
    async with httpx.AsyncClient(timeout=10,headers={'Accept':'application/json','User-Agent':'GeneAtlasEvidenceLab/0.1'}) as client:
        return await fetch_json(client,url,{'found':False} if allow_missing else None)

def normalize_gene_response(data):
    if data.get('error') or data.get('found') is False:return {'found':False}
    return {'found':True,**{k:v for k,v in data.items() if k in ('id','display_name','description','biotype','species','version','assembly_name')}}

@mcp.tool()
async def ensembl_lookup_gene(query:str)->dict:
    """Retrieve human gene by canonical symbol or Ensembl ID."""
    if not re.fullmatch(r'[A-Za-z0-9._-]{1,60}',query):raise ValueError('Invalid gene query')
    route='id' if query.upper().startswith('ENSG') else 'symbol/homo_sapiens'
    data=await get(f'https://rest.ensembl.org/lookup/{route}/{quote(query)}?content-type=application/json',allow_missing=True)
    return normalize_gene_response(data)

@mcp.tool()
async def ensembl_gene_phenotypes(ensembl_id:str)->list:
    """Retrieve all phenotype annotation rows in the bounded source response."""
    if not re.fullmatch(r'ENSG\d{11}',ensembl_id):raise ValueError('Invalid Ensembl ID')
    data=await get(f'https://rest.ensembl.org/phenotype/gene/homo_sapiens/{ensembl_id}?content-type=application/json&non_specified=0&tumour=0')
    return data

async def resolve_hpo(hpo_id,client):
    if not re.fullmatch(r'HP:\d{7}',hpo_id):raise ValueError('Invalid HPO ID')
    iri=quote('http://purl.obolibrary.org/obo/'+hpo_id.replace(':','_'),safe='')
    data=await fetch_json(client,'https://www.ebi.ac.uk/ols4/api/ontologies/hp/terms?iri='+iri,{})
    terms=data.get('_embedded',{}).get('terms',[])
    return next(({k:t.get(k) for k in ('obo_id','label','description','is_obsolete')} for t in terms if t.get('obo_id')==hpo_id),{})

@mcp.tool()
async def hpo_get_term(hpo_id:str)->dict:
    """Resolve HPO term in EBI OLS."""
    async with httpx.AsyncClient(timeout=10,headers={'Accept':'application/json'}) as client:
        return await resolve_hpo(hpo_id,client)

@mcp.tool()
async def hpo_search(query:str)->list:
    """Search HPO terms by name."""
    if not 1<=len(query)<=120:raise ValueError('Invalid query length')
    data=await get('https://www.ebi.ac.uk/ols4/api/search?q='+quote(query)+'&ontology=hp&rows=5')
    return [{k:r.get(k) for k in ('obo_id','label','description')} for r in data.get('response',{}).get('docs',[])]

@mcp.tool()
async def compare_hpo_ids(hpo_ids:list[str])->dict:
    """Verify up to fifty source IDs; return exact results and counts."""
    if len(hpo_ids)>50 or any(not re.fullmatch(r'HP:\d{7}',hid) for hid in hpo_ids):raise ValueError('Invalid HPO batch')
    semaphore=asyncio.Semaphore(6)
    async with httpx.AsyncClient(timeout=10,headers={'Accept':'application/json'},limits=httpx.Limits(max_connections=6)) as client:
        async def verify(hid):
            async with semaphore:
                term=await resolve_hpo(hid,client)
                return {'id':hid,'valid':bool(term) and not term.get('is_obsolete',False),'term':term}
        checked=await asyncio.gather(*(verify(hid) for hid in hpo_ids))
    return {'checked':checked,'requested_count':len(hpo_ids),'valid_count':sum(row['valid'] for row in checked)}

if __name__=='__main__':mcp.run(transport='streamable-http')
