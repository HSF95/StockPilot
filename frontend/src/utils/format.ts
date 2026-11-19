/** 展示层的格式化与枚举映射。数据库存的是编码，界面要显示成人能读的文案。 */

const moneyFmt = new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const qtyFmt = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 })

/** 金额：千分位 + 两位小数。金额为 null 时显示占位符，不显示 0.00。 */
export function money(value?: number | string | null): string {
  if (value === null || value === undefined || value === '') return '—'
  const n = Number(value)
  if (Number.isNaN(n)) return '—'
  return moneyFmt.format(n)
}

/** 数量：千分位，最多两位小数，整数不补零。 */
export function qty(value?: number | string | null): string {
  if (value === null || value === undefined || value === '') return '—'
  const n = Number(value)
  if (Number.isNaN(n)) return '—'
  return qtyFmt.format(n)
}

/** 大额金额压缩成「万 / 亿」，驾驶舱指标条空间有限。 */
export function compactMoney(value?: number | null): string {
  const n = Number(value || 0)
  if (Math.abs(n) >= 1e8) return `${(n / 1e8).toFixed(2)} 亿`
  if (Math.abs(n) >= 1e4) return `${(n / 1e4).toFixed(1)} 万`
  return moneyFmt.format(n)
}

/** 时间：后端返回 ISO 或 "YYYY-MM-DD HH:mm"，统一截到分钟。 */
export function dt(value?: string | null): string {
  if (!value) return '—'
  return String(value).replace('T', ' ').slice(0, 16)
}

export function day(value?: string | null): string {
  if (!value) return '—'
  return String(value).slice(0, 10)
}

export type StatusTone = 'success' | 'warning' | 'danger' | 'muted' | 'info'

interface StatusMeta {
  label: string
  tone: StatusTone
}

const ORDER_STATUS: Record<string, StatusMeta> = {
  draft: { label: '草稿', tone: 'info' },
  confirmed: { label: '已确认', tone: 'success' },
  voided: { label: '已作废', tone: 'muted' },
}

export function orderStatus(status?: string): StatusMeta {
  return ORDER_STATUS[status || ''] || { label: status || '—', tone: 'muted' }
}

const LEDGER_BIZ: Record<string, StatusMeta> = {
  IN: { label: '入库', tone: 'success' },
  OUT: { label: '出库', tone: 'warning' },
  TRANSFER_OUT: { label: '移出', tone: 'info' },
  TRANSFER_IN: { label: '移入', tone: 'info' },
  ADJUST: { label: '盘点调整', tone: 'danger' },
}

export function ledgerBiz(type?: string): StatusMeta {
  return LEDGER_BIZ[type || ''] || { label: type || '—', tone: 'muted' }
}

/** 今天往前 n 天的日期数组，用于报表默认区间。 */
export function recentDays(n: number): Date[] {
  const list: Date[] = []
  const today = new Date()
  for (let i = n - 1; i >= 0; i -= 1) {
    const d = new Date(today)
    d.setDate(today.getDate() - i)
    list.push(d)
  }
  return list
}

/** el-date-picker 需要 YYYY-MM-DD 字符串，浏览器时区直接取本地值。 */
export function toDateStr(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const dayOfMonth = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${dayOfMonth}`
}
