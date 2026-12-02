<script setup lang="ts">
// 云主机：已注册的机器和云实例（创建任务并入实例显示）。
import { NButton, NTooltip } from 'naive-ui'
import { computed, onActivated } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import ViewToggle from '@/components/ViewToggle.vue'
import { useViewMode } from '@/lib/viewMode'
import { groupMachines, workerOnline } from '@/lib/workers'
import { refreshInstances } from '@/stores/cloud'
import { cloud, heartbeatTimeout, status } from '@/stores/status'
import CloudBindDialog from './CloudBindDialog.vue'
import CloudInstances from './CloudInstances.vue'
import CloudProvidersDialog from './CloudProvidersDialog.vue'
import AddWorkerDialog from './AddWorkerDialog.vue'
import LocalWorkerCard from './LocalWorkerCard.vue'
import { addWorkerOpen, openLaunch, providersOpen } from './dialogs'
import InstanceDeployDialog from './InstanceDeployDialog.vue'
import LaunchDialog from './LaunchDialog.vue'
import LaunchLogDialog from './LaunchLogDialog.vue'
import WorkerCard from './WorkerCard.vue'
import WorkerRow from './WorkerRow.vue'
import { t } from '@/i18n'

const machineView = useViewMode('machines')
const workers = computed(() => status.value?.workers || [])
const machines = computed(() => groupMachines(workers.value, heartbeatTimeout.value))
/** 桌面版：本机识别还没跑起来（等待下载、安装中、出错）时单独显示进度；跑起来后本机出现在列表里。 */
const localWorker = computed(() => {
  const local = status.value?.local_worker
  if (!local || local.phase === 'off') return null
  // 识别程序在运行时，只有当前识别模式缺模型才显示。
  return local.phase !== 'running' || local.missing?.length ? local : null
})
/** 没有可创建云主机的平台（含 SSH 机器）时，禁用“创建云主机”。 */
const canLaunch = computed(() => !!cloud.value?.launch_providers.length)
const providerCount = computed(() => (cloud.value?.providers_configured ? cloud.value.launch_providers.length : 0))

const summary = computed(() => {
  if (!status.value) return t('common.loading')
  const list = machines.value
  if (!list.length) return localWorker.value && localWorker.value.phase !== 'running' ? t('compute.local.summary') : t('compute.noMachines')
  const busy = list.reduce((total, machine) => total + machine.busyCount, 0)
  const restoring = workers.value.filter((w) => w.task_kind === 'restore' && w.current_job_id && workerOnline(w, heartbeatTimeout.value)).length
  return t('compute.summary', { count: list.length, online: list.filter((machine) => machine.onlineCount).length })
    + (busy ? t('compute.busy', { count: busy }) + (restoring ? t('compute.restoring', { count: restoring }) : '') : t('compute.idle'))
})
const offlineTip = computed(() => t('compute.offlineAfter', { value: heartbeatTimeout.value }))

onActivated(() => {
  if (cloud.value?.providers_configured) void refreshInstances()
})
</script>

<template>
  <section class="pane">
    <div class="page-head">
      <div class="page-title"><h2>{{ t('compute.title') }}</h2><p class="page-sub" :title="offlineTip">{{ summary }}</p></div>
      <div class="page-actions">
        <NButton @click="addWorkerOpen = true">
          <template #icon><AppIcon name="plus" /></template>{{ t('compute.addWorker') }}
        </NButton>
        <NButton @click="providersOpen = true">
          <template #icon><AppIcon name="cloud" /></template>{{ t('cloud.platform') }}<span v-if="providerCount" class="btn-count" style="margin-left: 6px">{{ providerCount }}</span>
        </NButton>
        <NTooltip :disabled="canLaunch || !cloud">
          <template #trigger>
            <!-- 禁用的按钮不响应鼠标，提示挂在外层 span 上。 -->
            <span><NButton type="primary" :disabled="!canLaunch" @click="openLaunch()"><template #icon><AppIcon name="plus" /></template>{{ t('compute.create') }}</NButton></span>
          </template>
          {{ t('compute.launch.noProvider') }}
        </NTooltip>
      </div>
    </div>

    <div class="section-head">
      <h3>{{ t('compute.machines') }}</h3><span class="section-sub">{{ t('compute.machinesHelp') }}</span>
      <span class="spacer" />
      <ViewToggle v-if="machines.length" v-model="machineView" />
    </div>
    <LocalWorkerCard v-if="localWorker" :worker="localWorker" />
    <div v-if="machines.length && machineView === 'list'" class="card table-wrap">
      <table class="jobs-table compute-table">
        <thead>
          <tr><th>{{ t('compute.col.machine') }}</th><th>{{ t('list.col.status') }}</th><th>{{ t('compute.col.usage') }}</th><th>{{ t('compute.col.memory') }}</th><th>{{ t('compute.col.task') }}</th><th>{{ t('compute.col.host') }}</th><th>{{ t('compute.col.capabilities') }}</th><th class="col-actions">{{ t('list.col.actions') }}</th></tr>
        </thead>
        <tbody><WorkerRow v-for="machine in machines" :key="machine.key" :machine="machine" /></tbody>
      </table>
    </div>
    <div v-else class="worker-grid">
      <WorkerCard v-for="machine in machines" :key="machine.key" :machine="machine" />
      <div v-if="!machines.length && !localWorker" class="empty">{{ t('compute.noMachines') }}</div>
    </div>

    <div class="cloud-area">
      <CloudInstances />
    </div>

    <AddWorkerDialog />
    <CloudBindDialog />
    <CloudProvidersDialog />
    <InstanceDeployDialog />
    <LaunchDialog />
    <LaunchLogDialog />
  </section>
</template>
