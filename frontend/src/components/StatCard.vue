<template>
  <div class="stat-card" :class="[tone, { 'is-clickable': clickable }]" @click="onClick">
    <div class="stat-head">
      <span class="stat-icon" :class="'tone-' + (tone || 'default')">
        <el-icon :size="15"><component :is="iconComponent" /></el-icon>
      </span>
      <span class="stat-label">{{ label }}</span>
    </div>
    <div class="stat-value" :class="'tone-' + (tone || 'default')">
      {{ text }}<span v-if="unit" class="unit">{{ unit }}</span>
    </div>
    <div v-if="hint" class="stat-hint">{{ hint }}</div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { fmtInt } from '@/utils/format'

const props = defineProps({
  label: { type: String, default: '' },
  value: { type: [Number, String], default: 0 },
  unit: { type: String, default: '' },
  hint: { type: String, default: '' },
  tone: { type: String, default: '' },
  clickable: { type: Boolean, default: false }
})
const emit = defineEmits(['click'])

const text = computed(() => fmtInt(props.value))

const iconComponent = computed(() => {
  const toneIcons = {
    warning: 'WarningFilled',
    danger: 'CircleCloseFilled',
    success: 'CircleCheckFilled',
    primary: 'DataLine'
  }
  return toneIcons[props.tone] || 'DocumentCopy'
})

function onClick() {
  if (props.clickable) emit('click')
}
</script>

<style scoped>
/* 静态态：描边 + 底色 + 字号表达层级，不带阴影
   hover：抬 3px 并浮起阴影（浮动卡片） */
.stat-card {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 14px 16px 16px;
  border-radius: var(--mm-radius);
  border: 1px solid var(--mm-glass-border);
  /* 5 张 KPI 卡同时开 backdrop-filter 太重：用略实的半透明底代替，
     玻璃感由背景透出 + 描边承担，滚动时不掉帧 */
  background: rgba(255, 255, 255, 0.86);
  transition: transform var(--mm-dur) var(--mm-ease), box-shadow var(--mm-dur) var(--mm-ease),
    border-color var(--mm-dur) var(--mm-ease);
}

html.dark .stat-card {
  background: rgba(28, 36, 56, 0.82);
}

.stat-card.is-clickable {
  cursor: pointer;
}

/* 浮动卡片：抬 3px + 阴影只在交互时出现 */
.stat-card.is-clickable:hover {
  transform: translateY(-3px);
  border-color: color-mix(in oklab, var(--mm-signal) 34%, var(--mm-glass-border));
  box-shadow: var(--mm-shadow-md);
}

.stat-card.is-clickable:focus-visible {
  outline: 2px solid var(--mm-signal);
  outline-offset: 2px;
}

.stat-head {
  display: flex;
  align-items: center;
  gap: 7px;
}

/* 图标不带渐变块：一块 tinted 底 + 当前语义色，比渐变徽章更安静 */
.stat-icon {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  flex: 0 0 22px;
  border-radius: var(--mm-radius-xs);
  background: color-mix(in oklab, var(--mm-ink) 8%, transparent);
  color: var(--mm-text-secondary);
}

.tone-primary.stat-icon {
  background: color-mix(in oklab, var(--mm-signal) 14%, transparent);
  color: var(--mm-signal);
}

.tone-warning.stat-icon {
  background: color-mix(in oklab, var(--mm-warning) 16%, transparent);
  color: var(--mm-warning);
}

.tone-danger.stat-icon {
  background: color-mix(in oklab, var(--mm-danger) 14%, transparent);
  color: var(--mm-danger);
}

.tone-success.stat-icon {
  background: color-mix(in oklab, var(--mm-success) 14%, transparent);
  color: var(--mm-success);
}

/* 等宽数字：这几个数要做加减比较 */
.stat-value {
  font-size: 28px;
  font-weight: 700;
  line-height: 1.15;
  letter-spacing: -0.02em;
  color: var(--mm-ink);
  font-variant-numeric: tabular-nums;
}

.unit {
  margin-left: 4px;
  font-size: 12px;
  font-weight: 500;
  color: var(--mm-text-muted);
  letter-spacing: 0;
}

.stat-value.tone-warning {
  color: var(--mm-warning);
}

.stat-value.tone-danger {
  color: var(--mm-danger);
}

.stat-value.tone-success {
  color: var(--mm-success);
}

.stat-value.tone-primary {
  color: var(--mm-ink);
}

@media (max-width: 640px) {
  .stat-value {
    font-size: 24px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .stat-card.is-clickable:hover {
    transform: none;
  }
}
</style>