<template>
  <el-select
    :model-value="modelValue"
    multiple
    filterable
    clearable
    collapse-tags
    collapse-tags-tooltip
    :placeholder="placeholder"
    style="width: 100%"
    @update:model-value="onChange"
  >
    <el-option
      v-for="opt in normalized"
      :key="opt.sn"
      :label="opt.sn"
      :value="opt.sn"
      :disabled="opt.disabled"
    >
      <span>{{ opt.sn }}</span>
      <span v-if="opt.hint" class="opt-hint">{{ opt.hint }}</span>
    </el-option>
  </el-select>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  modelValue: { type: Array, default: () => [] },
  options: { type: Array, default: () => [] },
  placeholder: { type: String, default: '选择序列号' }
})
const emit = defineEmits(['update:modelValue'])

const normalized = computed(() =>
  (props.options || []).map((item) => {
    if (typeof item === 'string') return { sn: item, hint: '', disabled: false }
    return {
      sn: item.sn || item.value || '',
      hint: item.holder_name || item.status_label || item.hint || '',
      disabled: item.disabled === true
    }
  }).filter((item) => item.sn)
)

function onChange(value) {
  emit('update:modelValue', value || [])
}
</script>

<style scoped>
.opt-hint {
  float: right;
  color: var(--mm-text-sub);
  font-size: 11px;
  margin-left: 12px;
}
</style>
