/**
 * 档案与字典的缓存。
 *
 * 字典项、仓库、项目在整站被反复用作下拉，且变动极少。集中缓存一次，
 * 各页面直接取，避免一进页面就并发五六个下拉请求。
 */
import { ref } from 'vue'
import { defineStore } from 'pinia'
import { dictApi, projectApi, warehouseApi, type Option } from '../api'

export const useMetaStore = defineStore('meta', () => {
  const dicts = ref<Record<string, Option[]>>({})
  const warehouses = ref<Option[]>([])
  const projects = ref<Option[]>([])
  const loaded = ref(false)
  let pending: Promise<void> | null = null

  async function load(force = false) {
    if (loaded.value && !force) return
    if (pending) return pending
    pending = (async () => {
      try {
        const [d, w, p] = await Promise.all([dictApi.options(), warehouseApi.options(), projectApi.options()])
        dicts.value = d || {}
        warehouses.value = w || []
        projects.value = p || []
        loaded.value = true
      } finally {
        // 失败也要解开，否则后续所有页面都会等一个永不完成的 Promise
        pending = null
      }
    })()
    return pending
  }

  /** 取某一类字典项的显示名，找不到时原样返回编码，避免界面出现空白。 */
  function label(type: string, value?: string | number | null): string {
    if (value === null || value === undefined || value === '') return '—'
    const hit = (dicts.value[type] || []).find((item) => String(item.value) === String(value))
    return hit ? hit.label : String(value)
  }

  function options(type: string): Option[] {
    return dicts.value[type] || []
  }

  function warehouseName(id?: number | null): string {
    if (!id) return '—'
    const hit = warehouses.value.find((item) => Number(item.value) === Number(id))
    return hit ? hit.label : `#${id}`
  }

  function reset() {
    dicts.value = {}
    warehouses.value = []
    projects.value = []
    loaded.value = false
  }

  return { dicts, warehouses, projects, loaded, load, label, options, warehouseName, reset }
})
