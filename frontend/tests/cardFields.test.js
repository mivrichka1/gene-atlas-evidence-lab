import {test} from 'node:test'
import assert from 'node:assert/strict'
import {cardFields} from '../src/cardFields.js'

test('empty-set MCP result retains undefined Jaccard, both empty sets and zero counts',()=>{
  const fields=Object.fromEntries(cardFields({intersection:[],union:[],intersection_count:0,union_count:0,jaccard:null}).map(f=>[f.key,f.value]))
  assert.deepEqual(fields,{intersection:'[]',union:'[]',intersection_count:0,union_count:0,jaccard:'Не определено (null)'})
})

test('synthetic HPO sets remain explicitly labelled in the compact card',()=>{
  assert.equal(cardFields({hpo_ids:['HP:0001166'],synthetic_set:true})[0].label,'HPO · учебный набор')
})
