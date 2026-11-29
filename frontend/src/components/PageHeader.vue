 <template>
   <div class="page-header">
     <div class="left">
       <div class="title-wrapper">
         <h2 class="ph-title">{{ title }}</h2>
         <slot name="badge" />
       </div>
       <div v-if="subtitle" class="ph-sub">{{ subtitle }}</div>
     </div>
     <div class="right">
       <slot name="extra" />
       <div v-if="$slots.actions" class="actions">
         <slot name="actions" />
       </div>
     </div>
   </div>
 </template>
 
 <script setup>
 defineProps({
   title: { type: String, default: '' },
   subtitle: { type: String, default: '' }
 })
 </script>
 
 <style scoped>
.page-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  /* 纵向间距统一交给 .mm-page 的 gap，避免 margin 与 gap 叠加 */
  margin: 0;
}

.title-wrapper {
  display: flex;
  align-items: center;
  gap: 10px;
}

.ph-title {
  font-size: 20px;
  font-weight: 700;
  margin: 0;
  /* 字距一律 0：只有 28px 的大数字才用负字距 */
  letter-spacing: 0;
  color: var(--mm-ink);
  line-height: 1.25;
}

.ph-sub {
  font-size: 12px;
  color: var(--mm-text-muted);
  margin-top: 5px;
  display: flex;
  align-items: center;
  gap: 8px;
  font-variant-numeric: tabular-nums;
}
 
 .right {
   display: flex;
   align-items: center;
   gap: 12px;
 }
 
 .actions {
   display: flex;
   align-items: center;
   gap: 8px;
 }
 </style>
