<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import AppIcon from './components/AppIcon.vue'
import EvidenceFragment from './components/EvidenceFragment.vue'
import {cardFields} from './cardFields.js'
const chats=ref([]), chatId=ref(''), runs=ref([]), active=ref(null), question=ref(''), tab=ref('Чат'), health=ref({}), tools=ref([]), skills=ref([]), trace=ref([]), error=ref(''), busy=ref(false), topK=ref(6), threshold=ref(.82), includeOld=ref(true), searchResults=ref(null), selectedTool=ref('get_reference_record'), argumentsText=ref('{}'), skillDetail=ref(null), chunkDetail=ref(null), traceFilter=ref('')
const toolLoading=ref(false), evidenceOpen=ref(false)
const navIcons={'Чат':'chat',RAG:'layers',MCP:'network',Skills:'terminal','Трасса':'trace'}
function chatTitle(c){return c.title==='Новый диалог' && c.id===chatId.value && runs.value.length ? runs.value[0].question : c.title}
const tabs=['Чат','RAG','MCP','Skills','Трасса']
const quickQuestions=['Что такое CFTR?','Покажи FBN1 и сравни наборы HPO: [HP:0001166] и [HP:0001166, HP:0001250].']
const statusLabel={running:'Выполняется',waiting_approval:'Ожидает разрешения',completed:'Проверено',stopped:'Остановлено',failed:'Ошибка'}
async function api(url, data) { const r=await fetch('/api'+url,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}); const value=await r.json(); if(!r.ok)throw Error(typeof value.detail==='string'?value.detail:'Проверьте параметры запроса'); return value }
async function attempt(fn){error.value='';try{return await fn()}catch(e){error.value=e.message}}
async function loadChats(){chats.value=await api('/chats')}
async function newChat(){
  tab.value='Чат';evidenceOpen.value=false
  busy.value=true;chatId.value='';runs.value=[];active.value=null;trace.value=[];question.value='';searchResults.value=null
  await attempt(async()=>{const c=await api('/chats',{});chatId.value=c.id;await loadChats()})
  busy.value=false
}
async function openChat(id){await attempt(async()=>{chatId.value=id;runs.value=(await api('/chats/'+id)).runs;active.value=runs.value.at(-1)||null;busy.value=!!active.value&&['running','waiting_approval'].includes(active.value.status);await refreshTrace()})}
async function refreshTrace(){if(active.value)trace.value=await api('/runs/'+active.value.id+'/trace')}
async function send(){if(!question.value.trim()||busy.value)return;await attempt(async()=>{const text=question.value;if(!chatId.value)await newChat();question.value='';busy.value=true;const r=await api('/chats/'+chatId.value+'/messages',{question:text,top_k:topK.value,threshold:threshold.value});active.value=r;runs.value.push(r);tab.value='Чат';await loadChats()});if(!active.value||active.value.status!=='running')busy.value=false}
async function poll(){if(!active.value||!['running','waiting_approval'].includes(active.value.status))return;await attempt(async()=>{const id=active.value.id;const r=await api('/runs/'+id);if(!active.value||active.value.id!==id)return;active.value=r;const i=runs.value.findIndex(v=>v.id===r.id);if(i>=0)runs.value[i]=r;busy.value=['running','waiting_approval'].includes(r.status);if(r.status==='completed' && r.chat_id==='rag' && r.outputs?.manual_result?.found)searchResults.value=r.outputs.manual_result;await refreshTrace()})}
async function approve(allow){await attempt(async()=>{active.value=await api('/runs/'+active.value.id+'/approval',{allow});busy.value=['running','waiting_approval'].includes(active.value.status);await poll()})}
async function search(){await attempt(async()=>{const result=await api('/rag/search',{question:question.value||'FBN1',top_k:topK.value,threshold:threshold.value});if(result.status==='waiting_approval'){active.value=result;busy.value=true}else searchResults.value=result})}
async function build(){busy.value=true;await attempt(async()=>{const r=await api('/rag/build',{});if(r.status==='waiting_approval'){active.value=r;busy.value=true;return}health.value=await api('/health');searchResults.value=null});busy.value=false}
const tool=computed(()=>tools.value.find(t=>t.name===selectedTool.value))
async function fillTool(){toolLoading.value=true;try{health.value=await api('/health');const name=selectedTool.value;const snap=health.value.snapshot;const defaults={get_reference_record:{entity_type:'gene',query:'FBN1',snapshot:snap},calculate_phenotype_overlap:{a:['HP:0001166'],b:['HP:0001166','HP:0001250'],snapshot:snap},ensembl_lookup_gene:{query:'FBN1'},ensembl_gene_phenotypes:{ensembl_id:'ENSG00000166147'},hpo_get_term:{hpo_id:'HP:0001166'},hpo_search:{query:'Arachnodactyly'},compare_hpo_ids:{hpo_ids:['HP:0001166']},open_targets_search:{query:'FBN1'},read_skill:{name:'gene-reference-review'},run_script:{name:'phenotype-overlap',script:'validate_hpo_set.py',data:{ids:['HP:0001166']}}};argumentsText.value=JSON.stringify(defaults[name]||{},null,2)}finally{toolLoading.value=false}}
async function callTool(){busy.value=true;await attempt(async()=>{active.value=await api('/tools/call',{tool:selectedTool.value,arguments:JSON.parse(argumentsText.value)});await refreshTrace()});busy.value=false}
async function readSkill(name){await attempt(async()=>{skillDetail.value=await api('/skills/'+name)})}
async function runSkillScript(name){selectedTool.value='run_script';await fillTool();argumentsText.value=JSON.stringify(name==='gene-reference-review'?{name,script:'prepare_gene_query.py',data:{query:'FBN1'}}:{name,script:'validate_hpo_set.py',data:{ids:['HP:0001166']}},null,2);tab.value='MCP'}
const includeOldInSearch=ref(true)
const visibleRagResults=computed(()=>(searchResults.value?.found ?? []).filter(c=>includeOldInSearch.value||c.status!=='deprecated'))
const evidenceVisible=computed(()=>tab.value==='Чат' && evidenceOpen.value)
const evidenceResult=computed(()=>runs.value.at(-1))
const visibleFound=computed(()=>(evidenceResult.value?.found ?? []).filter(c=>includeOld.value||c.status!=='deprecated'))
const selectedIds=computed(()=>new Set((evidenceResult.value?.selected ?? []).map(c=>c.chunk_id)))

async function selectTab(nextTab){
  chunkDetail.value=null
  tab.value=nextTab
  if(nextTab==='MCP') await fillTool()
}

function cardRows(card){const data=card.data;if(Array.isArray(data))return data;if(data?.checked)return data.checked;return []}
function readable(value){return typeof value==='object'?pretty(value):value ?? 'Не определено'}
const filteredTrace=computed(()=>trace.value.filter(t=>JSON.stringify([t.agent,t.tool,t.event_type]).includes(traceFilter.value)))
const rpc=computed(()=>trace.value.flatMap(t=>t.result?.rpc||[]))
function pretty(v){return JSON.stringify(v,null,2)}
let timer
onMounted(async()=>{await attempt(async()=>{health.value=await api('/health');tools.value=await api('/tools');skills.value=await api('/skills');await loadChats();fillTool();if(chats.value.length)await openChat(chats.value[0].id)});timer=setInterval(poll,1200)})
onUnmounted(()=>clearInterval(timer))
</script>

<template>
<div class="shell">
  <aside class="sidebar">
    <a class="brand" href="/"><AppIcon name="dna"/><b>Gene Atlas</b></a>
    <button class="new" @click="newChat"><AppIcon name="plus"/>Новый диалог</button>
    <nav aria-label="Разделы"><button v-for="t in tabs" :key="t" class="nav" :class="{selected:tab===t}" :aria-current="tab===t?'page':undefined" @click="selectTab(t)"><AppIcon :name="navIcons[t]"/><span>{{t}}</span></button></nav>
    <div class="history-list"><p class="section-label">История</p><button v-for="c in chats.slice(0,12)" :key="c.id" class="history" :class="{current:c.id===chatId}" :title="chatTitle(c)" @click="openChat(c.id);tab='Чат'">{{chatTitle(c)}}</button></div>
    <div class="sidebar-bottom" :title="health.model"><span class="dot" :class="{offline:!health.router_configured}"></span>{{health.router_configured?'RouterAI':'Нет ключа RouterAI'}}</div>
  </aside>
  <main>
    <header><h1>{{tab==='Чат'?'Чат':tab==='RAG'?'Поиск по базе':tab==='MCP'?'Инструменты':tab==='Skills'?'Skills':'Трасса'}}</h1><button v-if="tab==='Чат'" class="sources-toggle" aria-controls="chat-fragments" :aria-expanded="evidenceOpen" @click="evidenceOpen=!evidenceOpen"><AppIcon name="book"/>Источники</button></header>
    <div v-if="error" class="alert" role="alert">{{error}}</div>
    <div class="work-area" :class="{'sources-hidden':!evidenceVisible,'empty-chat':tab==='Чат'&&!runs.length}">
      <section class="primary">
        <template v-if="tab==='Чат'">
          <div v-if="!runs.length" class="welcome"><h2>Что хотите узнать?</h2><p>Гены, фенотипы и проверяемые источники</p></div>
          <article v-for="r in runs" :key="r.id" class="conversation"><div class="user-message"><p>{{r.question}}</p></div><div class="answer"><span class="answer-label">Gene Atlas <span class="status-pill" :class="r.status">{{statusLabel[r.status]}}</span></span><template v-if="r.status==='completed'"><p v-for="(claim,i) in r.answer" :key="i">{{claim.text}} <button class="citation" v-for="id in claim.chunk_ids" :key="id" @click="attempt(async()=>chunkDetail=await api('/chunks/'+id))">{{id}}</button></p><div v-for="(card,i) in r.cards" :key="i" class="data-card"><b>{{card.query||card.source||'Сходство наборов'}} <span class="card-origin">MCP</span></b><div class="card-citations"><button class="citation" v-for="id in (card.chunk_ids||[card.chunk_id])" :key="id" @click="attempt(async()=>chunkDetail=await api('/chunks/'+id))">{{id}}</button></div><dl v-if="cardFields(card).length"><template v-for="field in cardFields(card)" :key="field.key"><dt>{{field.label}}</dt><dd>{{field.value}}</dd></template></dl><details class="raw-data"><summary>Данные инструмента<span v-if="cardRows(card).length"> · {{cardRows(card).length}} записей</span></summary><div v-if="cardRows(card).length" class="table-scroll"><table><thead><tr><th>Запись</th><th>Поля источника MCP</th></tr></thead><tbody><tr v-for="(row,index) in cardRows(card)" :key="index"><td>{{index+1}}</td><td><pre>{{pretty(row)}}</pre></td></tr></tbody></table></div><pre v-else>{{pretty(card.data||card)}}</pre></details></div></template><p v-else-if="r.status==='running'" class="muted">Поиск, инструменты и проверка ответа…</p><p v-else-if="r.status==='stopped'">{{r.detail}} <small>Причина: {{r.stop_reason}} · шаг {{r.step}} · {{r.agent}}</small></p><p v-else>Ожидается решение по внешнему действию.</p></div></article>
          <form class="composer" @submit.prevent="send"><textarea v-model="question" placeholder="Спросите о гене или фенотипе…" aria-label="Вопрос" @keydown.ctrl.enter.prevent="send" @keydown.meta.enter.prevent="send"></textarea><div><small>Учебный справочник · не для диагностики и лечения</small><button class="primary-button send-button" aria-label="Отправить" title="Отправить · ⌘/Ctrl + Enter" :disabled="busy||!question.trim()"><AppIcon :name="busy?'layers':'arrow'"/></button></div></form>
          <div v-if="!runs.length" class="example-list"><button @click="question=quickQuestions[0]">Что такое CFTR? <AppIcon name="right"/></button><button @click="question=quickQuestions[1]">Сравнить наборы HPO <AppIcon name="right"/></button></div>
        </template>
        <template v-if="tab==='RAG'"><div class="panel"><h2>Параметры поиска</h2><label>Запрос<input v-model="question" placeholder="FBN1"></label><div class="two"><label>Top K<input type="number" min="1" max="20" v-model.number="topK"></label><label>Порог cosine similarity<input type="number" min="0" max="1" step="0.01" v-model.number="threshold"></label></div><p class="muted">Score — сходство эмбеддингов, а не вероятность правильности.</p><div class="actions"><button class="primary-button" @click="search">Найти фрагменты</button><button @click="build" :disabled="busy">Перестроить индекс</button></div><details><summary>Индекс и модель</summary><pre>{{pretty({snapshot:health.snapshot,index:health.index_snapshot,model:'multilingual-e5-small · ONNX int8'})}}</pre></details></div>
          <section v-if="searchResults" class="panel" aria-labelledby="rag-results-title">
            <h2 id="rag-results-title">Результаты поиска</h2>
            <p>Найдено: {{searchResults.found.length}} · актуальных: {{searchResults.selected.length}}</p>
            <p v-if="!searchResults.found.length" class="muted">Фрагменты не найдены.</p>
            <template v-else>
              <label class="checkbox"><input type="checkbox" v-model="includeOldInSearch"> Показывать устаревшие</label>
              <p v-if="!visibleRagResults.length" class="muted">Найдены только устаревшие фрагменты.</p>
              <EvidenceFragment v-for="c in visibleRagResults" :key="c.chunk_id" :c="c" :selected="c.status==='current'" selected-label="Подходит для контекста"/>
            </template>
          </section>
        </template>
        <template v-if="tab==='MCP'"><div class="panel"><h2>Вызов инструмента</h2><label>Инструмент<select aria-label="Инструмент" v-model="selectedTool" @change="fillTool"><option v-for="t in tools" :key="t.name" :value="t.name">{{t.name}} · {{t.source}} · {{t.permission}}</option></select></label><label>Аргументы JSON<textarea class="code" v-model="argumentsText" rows="9"></textarea></label><button class="primary-button" @click="callTool" :disabled="busy||toolLoading">Выполнить инструмент</button><details><summary>Строгая схема</summary><pre>{{pretty(tool?.schema)}}</pre></details><div v-if="active?.outputs?.manual_result"><h3>Результат</h3><pre>{{pretty(active.outputs.manual_result.data ?? active.outputs.manual_result)}}</pre></div><p v-if="active?.stop_reason" class="alert">{{active.detail}} · {{active.stop_reason}}</p></div><div class="panel"><h2>JSON-RPC</h2><p v-if="!rpc.length" class="muted">Запустите MCP-инструмент, чтобы увидеть initialize, tools/list или tools/call.</p><details v-for="(event,i) in rpc" :key="i"><summary><AppIcon :name="event.direction==='out'?'right':'download'"/>{{event.direction==='out'?'Запрос':'Ответ'}} · {{event.packet.method||'result'}} · id {{event.packet.id}}</summary><pre>{{pretty(event.packet)}}</pre></details></div></template>
        <template v-if="tab==='Skills'"><div class="panel" v-for="s in skills" :key="s.name"><span class="eyebrow">УРОВЕНЬ 1 · КАТАЛОГ</span><h2>{{s.name}}</h2><p>{{s.description}}</p><div class="actions"><button @click="readSkill(s.name)">Читать SKILL.md</button><button @click="runSkillScript(s.name)">Перейти к запуску скрипта</button></div></div><div v-if="skillDetail" class="panel"><span class="eyebrow">УРОВЕНЬ 2 · ИНСТРУКЦИИ</span><pre>{{skillDetail.body}}</pre></div></template>
        <template v-if="tab==='Трасса'"><div class="panel"><div class="actions"><input v-model="traceFilter" placeholder="Фильтр по агенту или инструменту"><a v-if="active" class="button" :href="'/api/runs/'+active.id+'/export'"><AppIcon name="download"/>Скачать JSONL</a></div><p v-if="!trace.length" class="muted">Выберите диалог или выполните инструмент.</p><details v-for="row in filteredTrace" :key="row.seq||row.step"><summary><span class="step">{{row.seq||row.step}}</span> {{row.agent}} · {{row.tool||row.event_type}} <span v-if="row.stop_reason" class="warning">{{row.stop_reason}}</span></summary><pre>{{pretty(row)}}</pre></details></div></template>
      </section>
      <aside v-if="tab==='Чат'" v-show="evidenceVisible" id="chat-fragments" class="evidence"><div class="evidence-title"><h2><AppIcon name="book"/>Фрагменты <span>{{visibleFound.length}}</span></h2></div><label class="checkbox"><input type="checkbox" v-model="includeOld"> Показывать устаревшие</label><div v-if="!visibleFound.length" class="evidence-empty"><AppIcon name="book"/><p>Пока нет источников</p></div><EvidenceFragment v-for="c in visibleFound" :key="c.chunk_id" :c="c" :selected="selectedIds.has(c.chunk_id)"/></aside>
    </div>
    <div v-if="active" class="run-bar" :class="active.status"><span class="dot"></span><b>{{statusLabel[active.status]}}</b><span>Шаг {{active.step}} · {{active.agent}}</span><span v-if="active.stop_reason">{{active.stop_reason}}</span><button aria-label="Открыть трассу" @click="tab='Трасса';refreshTrace()">Трасса <AppIcon name="right"/></button></div>
    <div v-if="active?.status==='waiting_approval'" class="approval" role="dialog" aria-label="Разрешение внешнего вызова"><h2>Разрешить обращение к источнику?</h2><p>{{active.pending.source}} · {{active.pending.tool}}</p><pre>{{pretty(active.pending.arguments)}}</pre><p class="muted">Одноразовое разрешение. Запрос ещё не отправлен.</p><div class="actions"><button class="primary-button" @click="approve(true)">Разрешить один раз</button><button @click="approve(false)">Отклонить</button></div></div>
    <div v-if="chunkDetail" class="modal" @click.self="chunkDetail=null"><div class="panel"><button class="close" aria-label="Закрыть" @click="chunkDetail=null"><AppIcon name="close"/></button><h2>{{chunkDetail.chunk_id}}</h2><p>{{chunkDetail.text}}</p><small>{{chunkDetail.source_name}} · {{chunkDetail.version}}</small></div></div>
  </main>
</div>
</template>
