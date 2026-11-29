 <template>
   <el-tag 
     :type="tagType" 
     size="small" 
     :effect="tagEffect"
     disable-transitions
     class="status-tag"
   >
     <el-icon v-if="hasIcon" style="margin-right: 4px; vertical-align: middle;">
       <component :is="iconComponent" />
     </el-icon>
     {{ label || fallbackLabel }}
   </el-tag>
 </template>
 
 <script setup>
 import { computed } from 'vue'
 
 const props = defineProps({
   status: { type: String, default: '' },
   label: { type: String, default: '' },
   showIcon: { type: Boolean, default: false }
 })
 
 const MAP = {
   draft: { type: 'info', label: '草稿', icon: 'Edit', effect: 'light' },
   pending: { type: 'warning', label: '待 PM 确认', icon: 'Clock', effect: 'light' },
   partial_lent: { type: 'primary', label: '部分借出', icon: 'Minus', effect: 'light' },
   lent: { type: 'primary', label: '已借出', icon: 'CircleCheck', effect: 'plain' },
   pending_return: { type: 'warning', label: '待确认归还', icon: 'Clock', effect: 'light' },
   partial_returned: { type: 'primary', label: '部分归还', icon: 'Minus', effect: 'light' },
   returned: { type: 'success', label: '已归还', icon: 'CircleCheck', effect: 'plain' },
   rejected: { type: 'danger', label: '已拒绝', icon: 'CircleClose', effect: 'light' },
   timed_out: { type: 'info', label: '已退回', icon: 'RefreshLeft', effect: 'light' },
   cancelled: { type: 'info', label: '已取消', icon: 'Close', effect: 'light' },
   void: { type: 'info', label: '已作废', icon: 'Delete', effect: 'light' },
   in_stock: { type: 'success', label: '在库', icon: 'Box', effect: 'plain' },
   borrowed: { type: 'primary', label: '借出', icon: 'Upload', effect: 'plain' },
   inbound: { type: 'success', label: '入库', icon: 'Download', effect: 'light' },
   lend: { type: 'primary', label: '借出', icon: 'Upload', effect: 'light' },
   return: { type: 'success', label: '归还', icon: 'Download', effect: 'light' },
   reverse: { type: 'danger', label: '冲正', icon: 'RefreshLeft', effect: 'light' },
   adjust: { type: 'warning', label: '调整', icon: 'EditPen', effect: 'light' },
   active: { type: 'success', label: '进行中', icon: 'VideoPlay', effect: 'plain' },
   closed: { type: 'info', label: '已结项', icon: 'CircleCheck', effect: 'light' },
   archived: { type: 'info', label: '已归档', icon: 'FolderOpened', effect: 'light' },
   in: { type: 'success', label: '增加', icon: 'Plus', effect: 'light' },
   out: { type: 'warning', label: '减少', icon: 'Minus', effect: 'light' }
 }
 
 const tagType = computed(() => {
   const found = MAP[props.status]
   return found ? found.type : 'info'
 })
 
 const tagEffect = computed(() => {
   const found = MAP[props.status]
   return found ? found.effect : 'light'
 })
 
 const fallbackLabel = computed(() => {
   const found = MAP[props.status]
   if (found) return found.label
   return props.status || '—'
 })
 
 const hasIcon = computed(() => props.showIcon && MAP[props.status]?.icon)
 
 const iconComponent = computed(() => {
   const found = MAP[props.status]
   return found?.icon || 'InfoFilled'
 })
 </script>
 
 <style scoped>
 .status-tag {
   font-weight: 500;
 }
 </style>
