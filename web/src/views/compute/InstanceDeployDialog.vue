<script setup lang="ts">
// 对运行中的云主机安装或启动服务：选择服务和自动关机模式，提交后复用开机安装流水线。
import { NButton, NModal, NSelect } from 'naive-ui'
import { ref, watch } from 'vue'
import { api, type ShutdownMode } from '@/api'
import HelpTip from '@/components/HelpTip.vue'
import { serviceOptions, shutdownModeOptions } from '@/lib/cloud'
import { toast } from '@/lib/feedback'
import { refreshInstances } from '@/stores/cloud'
import { refreshStatus } from '@/stores/status'
import { deployTarget } from './dialogs'
import { t } from '@/i18n'

const services = ref<string[]>(['asr'])
const mode = ref<ShutdownMode>('always')
const submitting = ref(false)

watch(deployTarget, (target) => {
  if (!target) return
  services.value = target.defaultServices.length ? [...target.defaultServices] : ['asr']
  mode.value = target.canShutdown ? target.defaultShutdownMode : 'off'
})

async function submit(): Promise<void> {
  const target = deployTarget.value
  if (!target) return
  if (!services.value.length) return toast.fail(t('compute.instance.deploySelectService'))
  submitting.value = true
  try {
    await api.deployCloudInstance(target.provider, target.instance.id, {
      services: services.value,
      shutdown_mode: target.canShutdown ? mode.value : 'off',
    })
    deployTarget.value = null
    toast.ok(t('compute.instance.deployStarted'))
    await Promise.all([refreshStatus(), refreshInstances()])
  } catch (error) {
    toast.error(t('compute.instance.deployFailed'), error)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <NModal
    :show="deployTarget !== null" preset="card" class="modal-card"
    :title="deployTarget ? t('compute.instance.deployTitle', { title: deployTarget.title }) : t('cloud.action.deploy')"
    @update:show="(show: boolean) => { if (!show) deployTarget = null }"
  >
    <p class="lead">{{ t('compute.instance.deployHelp') }}</p>
    <div class="dc-option">
      <span>{{ t('compute.instance.deployServices') }}<span class="required-mark" :title="t('common.required')" :aria-label="t('common.required')">*</span></span>
      <NSelect v-model:value="services" multiple :options="serviceOptions" :placeholder="t('compute.instance.deployServicesPlaceholder')" />
    </div>
    <label v-if="deployTarget?.canShutdown" class="dc-option">
      <span>{{ t('compute.afterJobs') }}<HelpTip :text="t('compute.launch.afterJobsHelp')" /></span>
      <NSelect v-model:value="mode" :options="shutdownModeOptions" />
    </label>
    <template #footer>
      <div class="modal-actions">
        <NButton @click="deployTarget = null">{{ t('common.cancel') }}</NButton>
        <NButton type="primary" :loading="submitting" @click="submit">{{ t('cloud.action.deploy') }}</NButton>
      </div>
    </template>
  </NModal>
</template>
