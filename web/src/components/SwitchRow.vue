<script setup lang="ts">
// 带说明文字的开关行。点击整行任意位置（除问号提示外）均可切换。
import { NSwitch } from 'naive-ui'
import HelpTip from './HelpTip.vue'
const props = defineProps<{ label: string; tip?: string; help?: string; disabled?: boolean }>()
const value = defineModel<boolean>({ required: true })

function onRowClick(event: MouseEvent): void {
  if (props.disabled) return
  if ((event.target as HTMLElement | null)?.closest('.tip')) return
  value.value = !value.value
}
</script>

<template>
  <div class="switch-row" :class="{ disabled }" @click="onRowClick">
    <span>
      <span class="field-label">{{ label }}<HelpTip v-if="tip" :text="tip" /></span>
      <span v-if="help" class="field-help">{{ help }}</span>
    </span>
    <NSwitch v-model:value="value" :disabled="disabled" @click.stop />
  </div>
</template>
