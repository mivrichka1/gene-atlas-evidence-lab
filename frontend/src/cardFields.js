const labels={identifier:'Идентификатор',name:'Название',hpo_ids:'Набор HPO',jaccard:'Сходство Жаккара',intersection:'Пересечение',union:'Объединение',intersection_count:'Общих элементов',union_count:'Всего элементов',note:'Примечание'}

// null and empty sets are meaningful MCP results, not missing information.
export function cardFields(card){
  return Object.entries(card)
    .filter(([key,value])=>labels[key] && !(key==='hpo_ids' && Array.isArray(value) && !value.length))
    .map(([key,value])=>({key,label:key==='hpo_ids' && card.synthetic_set?'HPO · учебный набор':labels[key],value:value===null?'Не определено (null)':Array.isArray(value)?value.length?value.join(', '):'[]':value}))
}
