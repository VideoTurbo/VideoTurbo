<script setup lang="ts">
// 提醒抽屉：最近 100 条提醒，支持全部已读、单条删除与一键清空。
import { NButton, NDrawer, NDrawerContent } from 'naive-ui'
import { ref, watch } from 'vue'
import { api, errorMessage, type Notice } from '@/api'
import AppIcon from '@/components/AppIcon.vue'
import { confirm, toast } from '@/lib/feedback'
import { fullDate } from '@/lib/format'
import { setNoticeSummary } from '@/stores/notices'
import { t } from '@/i18n'

const show = defineModel<boolean>({ required: true })
const items = ref<Notice[] | null>(null)
const error = ref('')
const marking = ref(false)
const clearing = ref(false)
const deleting = ref(new Set<number>())
const levels: Record<string, string> = { info: t('notices.level.info'), success: t('notices.level.success'), warning: t('notices.level.warning'), error: t('notices.level.error') }

watch(show, async (open) => {
  if (!open) return
  items.value = null
  error.value = ''
  try {
    const body = await api.notices()
    items.value = body.items || []
    setNoticeSummary(body)
  } catch (cause) {
    error.value = errorMessage(cause)
  }
})

async function markAllRead(): Promise<void> {
  marking.value = true
  try {
    setNoticeSummary(await api.markNoticesRead())
    const now = new Date().toISOString()
    items.value = (items.value || []).map((item) => ({ ...item, read_at: item.read_at || now }))
    toast.ok(t('notices.markedRead'))
  } catch (cause) {
    toast.error(t('notices.markFailed'), cause)
  } finally {
    marking.value = false
  }
}

async function removeOne(notice: Notice): Promise<void> {
  if (deleting.value.has(notice.id)) return
  deleting.value.add(notice.id)
  try {
    setNoticeSummary(await api.deleteNotice(notice.id))
    items.value = (items.value || []).filter((item) => item.id !== notice.id)
  } catch (cause) {
    toast.error(t('notices.deleteFailed'), cause)
  } finally {
    deleting.value.delete(notice.id)
  }
}

async function clearAll(): Promise<void> {
  if (!items.value?.length || clearing.value) return
  if (!await confirm(t('notices.clearConfirm'), { title: t('notices.clearTitle'), confirmLabel: t('notices.clearButton'), danger: true })) return
  clearing.value = true
  try {
    setNoticeSummary(await api.clearNotices())
    items.value = []
    toast.ok(t('notices.cleared'))
  } catch (cause) {
    toast.error(t('notices.clearFailed'), cause)
  } finally {
    clearing.value = false
  }
}
</script>

<template>
  <NDrawer v-model:show="show" :width="440" style="max-width: 100vw">
    <NDrawerContent closable>
      <template #header>
        <div class="notices-header">
          <span>{{ t('notices.title') }}</span>
          <NButton size="small" :disabled="!items?.length || clearing" :loading="marking" @click="markAllRead">{{ t('notices.markAll') }}</NButton>
          <NButton size="small" type="error" secondary :disabled="!items?.length || marking" :loading="clearing" @click="clearAll">{{ t('notices.clearAll') }}</NButton>
        </div>
      </template>
      <div v-if="error" class="warning bad">{{ t('notices.loadFailed', { error }) }}</div>
      <div v-else-if="!items" class="muted">{{ t('common.loading') }}</div>
      <div v-else-if="!items.length" class="empty">{{ t('notices.empty') }}</div>
      <div v-for="notice in items || []" :key="notice.id" class="notice-item" :class="[`lv-${notice.level}`, { unread: !notice.read_at }]">
        <div class="notice-head">
          <b>{{ notice.title }}</b>
          <span v-if="!notice.read_at" class="notice-read-state">{{ t('notices.unread') }}</span>
          <NButton
            size="tiny" quaternary class="notice-delete" :disabled="deleting.has(notice.id)"
            :aria-label="t('notices.deleteLabel', { title: notice.title })"
            @click="removeOne(notice)"
          ><template #icon><AppIcon name="x" /></template></NButton>
        </div>
        <div class="notice-msg">{{ notice.message }}</div>
        <div class="notice-meta">{{ levels[notice.level] || notice.level }} · {{ fullDate(notice.created_at) }}</div>
      </div>
    </NDrawerContent>
  </NDrawer>
</template>
