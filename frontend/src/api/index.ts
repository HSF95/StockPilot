/**
 * 接口清单。
 *
 * 每个域一个对象，页面只引入需要的域，避免一个巨大的 api 对象导致改一处
 * 牵连全站。返回值类型以 any 为准：后端响应结构稳定，前端在页面里按字段
 * 使用即可，不必为每个响应维护一套 TS 接口（会让加字段变成两处改动）。
 */
import http from './http'

type Params = Record<string, unknown> | undefined

const get = <T = any>(url: string, params?: Params) => http.get<any, T>(url, { params })
const post = <T = any>(url: string, data?: unknown) => http.post<any, T>(url, data)
const put = <T = any>(url: string, data?: unknown) => http.put<any, T>(url, data)
const patch = <T = any>(url: string, data?: unknown) => http.patch<any, T>(url, data)
const del = <T = any>(url: string) => http.delete<any, T>(url)

export const authApi = {
  login: (data: { username: string; password: string }) =>
    http.post<any, any>('/auth/login', data, { skipErrorToast: true } as any),
  me: () => get('/auth/me'),
}

export const dictApi = {
  options: () => get<Record<string, Option[]>>('/dict/options'),
  types: () => get<any[]>('/dict/types'),
  createType: (data: unknown) => post('/dict/types', data),
  updateType: (id: number, data: unknown) => put(`/dict/types/${id}`, data),
  deleteType: (id: number) => del(`/dict/types/${id}`),
  items: (params?: Params) => get<any[]>('/dict/items', params),
  createItem: (data: unknown) => post('/dict/items', data),
  updateItem: (id: number, data: unknown) => put(`/dict/items/${id}`, data),
  deleteItem: (id: number) => del(`/dict/items/${id}`),
}

export const codeRuleApi = {
  list: () => get<any[]>('/code-rules'),
  update: (id: number, data: unknown) => put(`/code-rules/${id}`, data),
  preview: (bizType: string) => get<{ preview: string }>(`/code-rules/${bizType}/preview`),
}

export const warehouseApi = {
  list: (params?: Params) => get('/warehouses', params),
  options: () => get<Option[]>('/warehouses/options'),
  create: (data: unknown) => post('/warehouses', data),
  update: (id: number, data: unknown) => put(`/warehouses/${id}`, data),
  remove: (id: number) => del(`/warehouses/${id}`),
  setStatus: (id: number, status: number) => patch(`/warehouses/${id}/status`, { status }),
}

export const materialApi = {
  list: (params?: Params) => get('/materials', params),
  options: (params?: Params) => get<MaterialOption[]>('/materials/options', params),
  nextCode: (categoryCode: string) =>
    get<{ code: string }>('/materials/next-code', { category_code: categoryCode }),
  create: (data: unknown) => post('/materials', data),
  update: (id: number, data: unknown) => put(`/materials/${id}`, data),
  remove: (id: number) => del(`/materials/${id}`),
  setStatus: (id: number, status: number) => patch(`/materials/${id}/status`, { status }),
}

export const projectApi = {
  list: (params?: Params) => get('/projects', params),
  options: () => get<Option[]>('/projects/options'),
  create: (data: unknown) => post('/projects', data),
  update: (id: number, data: unknown) => put(`/projects/${id}`, data),
  remove: (id: number) => del(`/projects/${id}`),
  setStatus: (id: number, status: number) => patch(`/projects/${id}/status`, { status }),
  materials: (id: number) => get<any[]>(`/projects/${id}/materials`),
  usage: (id: number) => get<any[]>(`/projects/${id}/usage`),
}

/** 入库、出库、移库三者的路径差异只在复数词，做法一致，用工厂收敛。 */
function orderApi(resource: 'inbounds' | 'outbounds' | 'transfers') {
  return {
    list: (params?: Params) => get(`/${resource}`, params),
    detail: (id: number) => get(`/${resource}/${id}`),
    create: (data: unknown) => post(`/${resource}`, data),
    update: (id: number, data: unknown) => put(`/${resource}/${id}`, data),
    remove: (id: number) => del(`/${resource}/${id}`),
    confirm: (id: number) => post(`/${resource}/${id}/confirm`),
    /** 撤回：已确认退回草稿并冲正库存，改完可重新确认 */
    recall: (id: number) => post(`/${resource}/${id}/recall`),
    void: (id: number) => post(`/${resource}/${id}/void`),
  }
}

export const inboundApi = orderApi('inbounds')
export const outboundApi = orderApi('outbounds')
export const transferApi = orderApi('transfers')

export const stocktakeApi = {
  list: (params?: Params) => get('/stocktakes', params),
  detail: (id: number) => get(`/stocktakes/${id}`),
  create: (data: unknown) => post('/stocktakes', data),
  saveItems: (id: number, items: { material_id: number; actual_qty: number }[]) =>
    put(`/stocktakes/${id}/items`, { items }),
  confirm: (id: number) => post(`/stocktakes/${id}/confirm`),
  void: (id: number) => post(`/stocktakes/${id}/void`),
  remove: (id: number) => del(`/stocktakes/${id}`),
}

export const inventoryApi = {
  list: (params?: Params) => get('/inventory', params),
  summary: (params?: Params) => get('/inventory/summary', params),
  ledger: (params?: Params) => get('/inventory/ledger', params),
  alerts: (params?: Params) => get<any[]>('/inventory/alerts', params),
  byWarehouse: () => get<any[]>('/inventory/by-warehouse'),
  byCategory: () => get<any[]>('/inventory/by-category'),
  materialBalance: (materialId: number) => get(`/inventory/${materialId}/by-warehouse`),
}

export const statsApi = {
  receiptIssue: (params?: Params) => get<any[]>('/stats/receipt-issue', params),
  consumption: (params?: Params) => get<any[]>('/stats/consumption', params),
  projectUsage: () => get<any[]>('/stats/project-usage'),
  materialTrend: (params?: Params) => get<any[]>('/stats/material-trend', params),
}

export const dashboardApi = {
  overview: () => get('/dashboard/overview'),
}

export interface Option {
  value: string | number
  label: string
}

export interface MaterialOption extends Option {
  code: string
  name: string
  spec: string
  unit: string
  category_code: string
  ref_price: number
  available: number | null
}

export interface PageResult<T = any> {
  items: T[]
  total: number
  page: number
  page_size: number
}

/** 智能体对话：后端拉取 Dify 输出，写操作由后端按计划建单。 */
export const agentApi = {
  chat: (data: { message: string; conversation_id?: string }) =>
    http.post<any, any>('/agent/chat', data, { timeout: 90000 } as any),
}
