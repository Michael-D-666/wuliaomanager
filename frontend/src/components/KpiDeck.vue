<template>
  <div class="kpi-deck">
    <!-- 前 3 张固定 -->
    <StatCard
      v-for="card in fixedCards"
      :key="card.key"
      :label="card.label"
      :value="card.value"
      :unit="card.unit"
      :hint="card.hint"
      :tone="card.tone"
      :clickable="card.clickable"
      @click="$emit('select', card)"
    />

    <!-- 第 4 格：多余卡片叠在这里，按钮切换 -->
    <div v-if="stackCards.length" class="deck" :class="{ 'is-stacked': stackCards.length > 1 }">
      <StatCard
        v-for="(card, i) in stackCards"
        :key="card.key"
        class="deck__card"
        :class="{ 'is-active': i === stackIndex }"
        :label="card.label"
        :value="card.value"
        :unit="card.unit"
        :hint="card.hint"
        :tone="card.tone"
        :clickable="card.clickable"
        @click="$emit('select', card)"
      />

      <div v-if="stackCards.length > 1" class="deck__nav">
        <button type="button" class="deck__btn" :aria-label="`上一张：${prevLabel}`" @click="prev">
          <el-icon><ArrowLeft /></el-icon>
        </button>
        <span class="deck__pos" aria-live="polite">
          {{ stackIndex + 1 }}<span class="deck__of">/{{ stackCards.length }}</span>
        </span>
        <button type="button" class="deck__btn" :aria-label="`下一张：${nextLabel}`" @click="next">
          <el-icon><ArrowRight /></el-icon>
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ArrowLeft, ArrowRight } from '@element-plus/icons-vue'
import StatCard from '@/components/StatCard.vue'

const props = defineProps({
  // [{ key, label, value, unit, hint, tone, clickable }]
  cards: { type: Array, default: () => [] },
  // 一屏固定展示几张；第 visible 格用来叠放多余的卡片
  visible: { type: Number, default: 4 }
})
defineEmits(['select'])

const stackIndex = ref(0)

// 前 visible-1 张固定，其余进牌堆：永远占满 visible 格，不会留下空格子
const cut = computed(() => Math.max(props.visible - 1, 1))
const fixedCards = computed(() => props.cards.slice(0, cut.value))
const stackCards = computed(() => props.cards.slice(cut.value))

const prevLabel = computed(() => {
  const n = stackCards.value.length
  return n ? stackCards.value[(stackIndex.value - 1 + n) % n].label : ''
})

const nextLabel = computed(() => {
  const n = stackCards.value.length
  return n ? stackCards.value[(stackIndex.value + 1) % n].label : ''
})

function next() {
  const n = stackCards.value.length
  if (n < 2) return
  stackIndex.value = (stackIndex.value + 1) % n
}

function prev() {
  const n = stackCards.value.length
  if (n < 2) return
  stackIndex.value = (stackIndex.value - 1 + n) % n
}

// 卡片数量变化时复位，避免停在越界位置
function resetIfNeeded() {
  if (stackIndex.value >= stackCards.value.length) stackIndex.value = 0
}

defineExpose({ next, prev, resetIfNeeded })
</script>

<style scoped>
.kpi-deck {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  align-items: stretch;
}

/* 牌堆：所有叠层卡片落在同一格里，只有最上面那张可见。
   "下面还有卡"用两层错位的硬边阴影表达 —— 半透明卡片会透字，所以不用 opacity。 */
.deck {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
}

.deck__card {
  grid-area: 1 / 1;
  visibility: hidden;
  transition: box-shadow 180ms var(--mm-ease);
  pointer-events: none;
}

.deck__card.is-active {
  visibility: visible;
  pointer-events: auto;
}

.deck.is-stacked .deck__card.is-active {
  /* 给右下角的切换按钮留出空间，别压住 hint 文案 */
  padding-bottom: 34px;
  box-shadow:
    4px 4px 0 -1px color-mix(in oklab, var(--mm-ink) 10%, var(--mm-glass-strong)),
    8px 8px 0 -2px color-mix(in oklab, var(--mm-ink) 6%, var(--mm-glass-strong));
}

.deck__card.is-active:focus-within {
  outline: 2px solid var(--mm-signal);
  outline-offset: 2px;
}

/* 切换按钮：牌堆右下角，不压数值 */
.deck__nav {
  grid-area: 1 / 1;
  align-self: end;
  justify-self: end;
  z-index: 5;
  display: flex;
  align-items: center;
  gap: 1px;
  margin: 0 5px 5px 0;
  padding: 2px 4px;
  border-radius: 999px;
  background: var(--mm-glass-strong);
  border: 1px solid var(--mm-glass-border);
  backdrop-filter: var(--mm-blur);
  -webkit-backdrop-filter: var(--mm-blur);
}

.deck__btn {
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--mm-text-secondary);
  cursor: pointer;
  transition: background var(--mm-dur) var(--mm-ease), color var(--mm-dur) var(--mm-ease);
}

.deck__btn:hover {
  background: color-mix(in oklab, var(--mm-signal) 16%, transparent);
  color: var(--mm-signal);
}

.deck__btn:focus-visible {
  outline: 2px solid var(--mm-signal);
  outline-offset: 1px;
}

.deck__pos {
  padding: 0 2px;
  font-size: 11px;
  font-weight: 600;
  color: var(--mm-text-secondary);
  font-variant-numeric: tabular-nums;
}

.deck__of {
  font-weight: 400;
  color: var(--mm-text-muted);
}

@media (max-width: 900px) {
  .kpi-deck {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 480px) {
  .kpi-deck {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (prefers-reduced-motion: reduce) {
  .deck__card {
    transition: none;
  }
}
</style>