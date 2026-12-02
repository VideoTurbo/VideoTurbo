import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'
import { api } from '@/api'
import SwitchRow from '@/components/SwitchRow.vue'
import { status } from '@/stores/status'
import { unread } from '@/stores/notices'
import CloudBindDialog from '@/views/compute/CloudBindDialog.vue'
import { bindingMachine } from '@/views/compute/dialogs'
import NoticesDrawer from '@/views/shell/NoticesDrawer.vue'
import ScanDialog from '@/views/shell/ScanDialog.vue'

describe('full-row selection and notice deletion', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('toggles library selection when clicking anywhere on an option row in ScanDialog', async () => {
    status.value = {
      version: '0.2.0',
      media_libraries: [
        { id: 'lib-1', name: '电影库', enabled: true },
        { id: 'lib-2', name: '停用库', enabled: false },
      ],
      workers: [],
    }
    const wrapper = mount(ScanDialog, {
      props: { modelValue: false },
      global: { stubs: { Modal: { template: '<div><slot /><slot name="footer" /></div>' } } },
    })
    await wrapper.setProps({ modelValue: true })
    await nextTick()

    const rows = wrapper.findAll('.option')
    expect(rows).toHaveLength(2)
    expect(rows[0]!.classes()).toContain('checked')
    expect(rows[1]!.classes()).not.toContain('checked')

    // 点击文字区域（复选框外）应取消勾选，再点一次恢复勾选。
    await rows[0]!.find('span').trigger('click')
    expect(rows[0]!.classes()).not.toContain('checked')
    await rows[0]!.trigger('click')
    expect(rows[0]!.classes()).toContain('checked')

    // 直接点击复选框本身只切换一次，不会冒泡触发两次抵消。
    await rows[0]!.find('.n-checkbox').trigger('click')
    expect(rows[0]!.classes()).not.toContain('checked')

    // 停用的媒体库整行点击不生效。
    await rows[1]!.trigger('click')
    expect(rows[1]!.classes()).not.toContain('checked')
  })

  it('toggles SwitchRow when clicking the row text, but ignores HelpTip and disabled rows', async () => {
    const value = ref(false)
    const wrapper = mount({
      components: { SwitchRow },
      setup: () => ({ value }),
      template: '<SwitchRow v-model="value" label="双遍识别" tip="说明文字" />',
    })

    await wrapper.find('.field-label').trigger('click')
    expect(value.value).toBe(true)

    await wrapper.find('.n-switch').trigger('click')
    expect(value.value).toBe(false)

    await wrapper.find('.tip').trigger('click')
    expect(value.value).toBe(false)

    const disabledVal = ref(false)
    const disabledWrapper = mount({
      components: { SwitchRow },
      setup: () => ({ disabledVal }),
      template: '<SwitchRow v-model="disabledVal" label="禁用项" disabled />',
    })
    await disabledWrapper.find('.switch-row').trigger('click')
    expect(disabledVal.value).toBe(false)
  })

  it('selects an instance when clicking the option row text in CloudBindDialog', async () => {
    vi.spyOn(api, 'cloudInstances').mockResolvedValue([{
      provider: 'p',
      label: '测试云',
      instances: [
        { id: 'i-1', title: '主机一', status: 'running', status_text: '运行中', gpu_name: 'RTX 4090', gpu_count: 1 },
        { id: 'i-2', title: '主机二', status: 'running', status_text: '运行中', gpu_name: 'RTX 5090', gpu_count: 1 },
      ],
    }])
    bindingMachine.value = null
    const wrapper = mount(CloudBindDialog, {
      global: { stubs: { Modal: { template: '<div><slot /><slot name="footer" /></div>' } } },
    })
    bindingMachine.value = 'gpu-test'
    await flushPromises()

    const rows = wrapper.findAll('.option')
    expect(rows).toHaveLength(2)
    expect(rows[1]!.classes()).not.toContain('checked')

    await rows[1]!.find('b').trigger('click')
    expect(rows[1]!.classes()).toContain('checked')
    expect(rows[0]!.classes()).not.toContain('checked')
    bindingMachine.value = null
  })

  it('deletes a single notice directly from NoticesDrawer and updates unread count', async () => {
    vi.spyOn(api, 'notices').mockResolvedValue({
      unread: 2,
      latest_id: 2,
      items: [
        { id: 2, level: 'warning', title: '提醒二', message: '内容二', created_at: '2026-01-01T00:00:00Z', read_at: null },
        { id: 1, level: 'info', title: '提醒一', message: '内容一', created_at: '2026-01-01T00:00:00Z', read_at: null },
      ],
    })
    const delSpy = vi.spyOn(api, 'deleteNotice').mockResolvedValue({ unread: 1, latest_id: 1, deleted: true })

    const wrapper = mount(NoticesDrawer, {
      props: { modelValue: false },
      global: {
        stubs: {
          Drawer: { template: '<div><slot /></div>' },
          DrawerContent: { template: '<div><slot name="header" /><slot /></div>' },
        },
      },
    })
    await wrapper.setProps({ modelValue: true })
    await flushPromises()

    expect(wrapper.findAll('.notice-item')).toHaveLength(2)
    expect(unread.value).toBe(2)

    await wrapper.find('.notice-delete').trigger('click')
    await flushPromises()

    expect(delSpy).toHaveBeenCalledWith(2)
    expect(wrapper.findAll('.notice-item')).toHaveLength(1)
    expect(wrapper.text()).toContain('提醒一')
    expect(wrapper.text()).not.toContain('提醒二')
    expect(unread.value).toBe(1)
  })
})
