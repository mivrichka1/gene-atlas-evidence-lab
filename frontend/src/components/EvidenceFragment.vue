<script setup>
import AppIcon from './AppIcon.vue'

const props = defineProps({
  c: { type: Object, required: true },
  selected: Boolean,
  selectedLabel: { type: String, default: 'Выбран для контекста' },
})

function contextLabel() {
  if (props.c.status === 'deprecated') return 'Исключён: устаревший'
  return props.selected ? props.selectedLabel : 'Найден, не включён в контекст'
}
</script>

<template>
  <article class="chunk" :class="{deprecated: c.status === 'deprecated'}">
    <div class="actions">
      <b>{{c.chunk_id}}</b>
      <span class="badge">{{c.score?.toFixed(3) ?? 'MCP'}}</span>
    </div>
    <p>{{c.section}}</p>
    <span class="evidence-status" :class="{included: selected}">{{contextLabel()}}</span>
    <small>{{c.source_name}}<br>{{c.version}} · {{c.status === 'deprecated' ? 'Устаревший' : 'Актуальный'}}</small>
    <p v-if="c.status === 'deprecated'" class="excluded">
      {{c.superseded_by ? 'Заменён → ' + c.superseded_by : c.exclusion_reason || 'Устаревшая редакция'}}
    </p>
    <details>
      <summary>Показать фрагмент</summary>
      <p>{{c.text}}</p>
      <a v-if="c.source_url?.startsWith('https://')" :href="c.source_url" target="_blank" rel="noopener">
        Открыть источник <AppIcon name="external"/>
      </a>
    </details>
  </article>
</template>
