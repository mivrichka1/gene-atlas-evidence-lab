"""Official MCP SDK server. stdout is reserved for the stdio protocol."""
from typing import Literal
from mcp.server.fastmcp import FastMCP
from .records import reference_record, overlap

mcp=FastMCP('gene-atlas-reference',log_level='ERROR')

@mcp.tool()
def get_reference_record(entity_type:Literal['gene','hpo'],query:str,snapshot:str)->dict:
    """Return exact local table record with evidence and snapshot provenance."""
    return reference_record(entity_type,query,snapshot)

@mcp.tool()
def calculate_phenotype_overlap(a:list[str],b:list[str],snapshot:str)->dict:
    """Calculate Jaccard similarity for verified teaching HPO sets, not diagnosis."""
    return overlap(a,b,snapshot)

if __name__=='__main__':mcp.run(transport='stdio')
