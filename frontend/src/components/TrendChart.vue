<template>
  <div ref="chartEl" class="chart-box" :style="{ height: height + 'px' }" v-loading="loading"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import echarts from '@/utils/echarts'

const props = defineProps({
  type: { type: String, default: 'line' },
  categories: { type: Array, default: () => [] },
  series: { type: Array, default: () => [] },
  pieData: { type: Array, default: () => [] },
  height: { type: Number, default: 280 },
  loading: { type: Boolean, default: false }
})

const PALETTE = ['#5F86FF', '#A9C2FF', '#10B981', '#F59E0B', '#EF4444', '#2F3E66', '#8593AF']
// 减少动效偏好：图表直接落最终态，不做描线动画
const REDUCED = typeof window !== 'undefined' && window.matchMedia
  ? window.matchMedia('(prefers-reduced-motion: reduce)').matches
  : false
const chartEl = ref(null)
let chart = null
let observer = null

function buildOption() {
  if (props.type === 'pie') {
    return {
      color: PALETTE,
      tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
      legend: { bottom: 0, icon: 'circle', itemWidth: 8, itemHeight: 8, textStyle: { fontSize: 11 } },
      series: [
        {
          type: 'pie',
          radius: ['42%', '66%'],
          center: ['50%', '44%'],
          avoidLabelOverlap: true,
          itemStyle: { borderWidth: 2, borderColor: 'transparent' },
          label: { formatter: '{b} {c}', fontSize: 11 },
          data: props.pieData
        }
      ]
    }
  }
  const isBar = props.type === 'bar'
  return {
    color: PALETTE,
    // 一次性描出两条线（错开 90ms），是这一页唯一编排过的加载动效
    animation: !REDUCED,
    animationDuration: 900,
    animationEasing: 'cubicOut',
    animationDelay: (idx) => idx * 90,
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255,255,255,0.94)',
      borderColor: '#DDE5F7',
      borderWidth: 1,
      padding: [8, 12],
      textStyle: { color: '#2F3E66', fontSize: 12 },
      extraCssText: 'border-radius:8px;box-shadow:0 6px 18px -6px rgba(47,62,102,.18);backdrop-filter:blur(8px)'
    },
    legend: {
      top: 0,
      right: 0,
      icon: 'roundRect',
      itemWidth: 10,
      itemHeight: 6,
      textStyle: { fontSize: 11, color: '#5A6B8C' }
    },
    grid: { left: 8, right: 14, top: 34, bottom: 4, containLabel: true },
    xAxis: {
      type: 'category',
      boundaryGap: isBar,
      data: props.categories,
      axisLine: { lineStyle: { color: '#DDE5F7' } },
      axisTick: { show: false },
      axisLabel: { color: '#8593AF', fontSize: 11, hideOverlap: true }
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      splitLine: { lineStyle: { color: '#EDF2FC' } },
      axisLabel: { color: '#8593AF', fontSize: 11 }
    },
    series: (props.series || []).map((item) => ({
      name: item.name,
      type: item.type || props.type,
      smooth: true,
      showSymbol: false,
      barMaxWidth: 18,
      areaStyle: isBar ? undefined : { opacity: 0.1 },
      itemStyle: isBar ? { borderRadius: [4, 4, 0, 0] } : undefined,
      data: item.data || []
    }))
  }
}

function render() {
  if (!chart) return
  chart.setOption(buildOption(), true)
}

onMounted(() => {
  chart = echarts.init(chartEl.value)
  render()
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(() => chart && chart.resize())
    observer.observe(chartEl.value)
  } else {
    window.addEventListener('resize', handleResize)
  }
})

function handleResize() {
  if (chart) chart.resize()
}

onBeforeUnmount(() => {
  if (observer) observer.disconnect()
  window.removeEventListener('resize', handleResize)
  if (chart) chart.dispose()
  chart = null
})

watch(
  () => [props.type, props.categories, props.series, props.pieData],
  () => render(),
  { deep: true }
)
</script>

<style scoped>
.chart-box {
  width: 100%;
}
</style>
