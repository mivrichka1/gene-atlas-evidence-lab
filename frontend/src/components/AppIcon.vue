<script setup>
defineProps({name:String})
const paths={
 dna:['M6 3c0 8 12 10 12 18','M18 3C18 11 6 13 6 21','M7 6h10','M9 10h6','M9 14h6','M7 18h10'],
 plus:['M12 5v14','M5 12h14'],chat:['M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7H4l-3 3V11.5A8.5 8.5 0 0 1 9.5 3h3a8.5 8.5 0 0 1 8.5 8.5Z'],
 layers:['m12 3 10 5-10 5L2 8Z','m2 12 10 5 10-5','m2 16 10 5 10-5'],
 network:['M12 8v5','m5 17 7-4 7 4'],terminal:['m4 6 6 6-6 6','M13 18h7'],trace:['M6 5v14h12','M6 12h12'],
 book:['M12 5v16','M3 4c3-1 6-1 9 1 3-2 6-2 9-1v15c-3-1-6-1-9 1-3-2-6-2-9-1Z'],
 arrow:['M12 19V5','m6 11 6-6 6 6'],right:['M4 12h16','m14 6 6 6-6 6'],external:['M15 3h6v6','m21 3-9 9','M10 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-5'],
 close:['m6 6 12 12','M6 18 18 6'],download:['M12 3v12','m7 10 5 5 5-5','M5 17v4h14v-4'],check:['m5 12 4 4L19 6'],chevron:['m9 5 7 7-7 7']}
</script>
<template><svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path v-for="(d,i) in paths[name]||paths.book" :key="i" :d="d"/><template v-if="name==='network'"><circle cx="12" cy="5" r="3"/><circle cx="4" cy="19" r="3"/><circle cx="20" cy="19" r="3"/></template><template v-if="name==='trace'"><circle cx="6" cy="4" r="2"/><circle cx="18" cy="12" r="2"/><circle cx="18" cy="19" r="2"/></template></svg></template>
