/**
 * 入库单文件解析工具。
 *
 * 目标：把 Excel / PDF / 图片三类文件统一转成「候选明细行」，供表单预览确认。
 * 本工具只负责"提取文字与数字"，不做材料匹配（见 matchMaterial.ts），
 * 也不直接写表单——识别结果必须经过用户核对，避免误填入库数据。
 *
 * 离线可用性：
 * - PDF 的 worker 走本地打包资源（pdf.worker.min.mjs?url）。
 * - OCR 的 worker / core / chi_sim 语言包放在 public/tesseract 下，
 *   页面以相对路径加载，不依赖外部 CDN。
 */
import * as XLSX from 'xlsx'
import * as pdfjsLib from 'pdfjs-dist'
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import { createWorker } from 'tesseract.js'

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl

export type FileKind = 'excel' | 'pdf' | 'image'

/** 一行候选明细：字段都是"原文提取值"，材料匹配在下一步完成。 */
export interface CandidateRow {
  material_name: string
  spec: string
  code: string
  qty: number | null
  unit_price: number | null
  unit: string
  remark: string
}

export interface ParseResult {
  rows: CandidateRow[]
  /** 从文件里抽出的纯文本，预览区展示给用户核对。 */
  plainText: string
  /** 非致命提示（例如某页无文字、某行没识别全）。 */
  warnings: string[]
}

const emptyRow = (): CandidateRow => ({
  material_name: '',
  spec: '',
  code: '',
  qty: null,
  unit_price: null,
  unit: '',
  remark: '',
})

/** 字段别名：识别表头用。英文统一转小写、去空格后比较。 */
const FIELD_ALIASES: Record<keyof CandidateRow, string[]> = {
  material_name: ['材料名称', '物料名称', '物资名称', '货品名称', '材料', '物料', '品名', '名称', 'material', 'itemname', 'name'],
  spec: ['规格型号', '规格', '型号', 'specification', 'spec'],
  code: ['材料编码', '物料编码', '材料编号', '编码', '编号', 'code', 'itemno'],
  qty: ['入库数量', '实收数量', '数量', 'qty', 'quantity'],
  unit_price: ['采购单价', '含税单价', '单价', '价格', 'unitprice', 'price'],
  unit: ['计量单位', '单位', 'unit'],
  remark: ['备注', '说明', 'remark', 'note'],
}

function norm(s: unknown): string {
  return String(s ?? '')
    .replace(/[\s\u3000]+/g, '')
    .replace(/[：:（）()【】\[\]]/g, '')
    .toLowerCase()
}

/** 从一个表头单元格判断它对应哪个字段，命中优先级按 FIELD_ALIASES 的声明顺序。 */
function detectField(cell: string): keyof CandidateRow | null {
  const n = norm(cell)
  if (!n) return null
  for (const field of Object.keys(FIELD_ALIASES) as (keyof CandidateRow)[]) {
    for (const alias of FIELD_ALIASES[field]) {
      if (n === alias) return field
    }
  }
  for (const field of Object.keys(FIELD_ALIASES) as (keyof CandidateRow)[]) {
    for (const alias of FIELD_ALIASES[field]) {
      if (n.includes(alias)) return field
    }
  }
  return null
}

/** 从单元格文本里抽第一个数字，支持千分位、货币符号、中文单位后缀。 */
function toNumber(v: unknown): number | null {
  if (typeof v === 'number' && Number.isFinite(v)) return v
  const m = String(v ?? '').replace(/,/g, '').match(/-?\d+(?:\.\d+)?/)
  if (!m) return null
  const num = Number(m[0])
  return Number.isFinite(num) ? num : null
}

function cellText(v: unknown): string {
  if (v === null || v === undefined) return ''
  return String(v).trim()
}

// ---------------------------------------------------------------- Excel

/** Excel：读首个工作表，自动定位表头行，按列名映射到候选行。 */
async function parseExcel(file: File): Promise<ParseResult> {
  const warnings: string[] = []
  const buf = await file.arrayBuffer()
  const wb = XLSX.read(new Uint8Array(buf), { type: 'array' })
  const sheet = wb.Sheets[wb.SheetNames[0]]
  if (!sheet) throw new Error('Excel 里没有可读取的工作表')
  const grid = XLSX.utils.sheet_to_json<unknown[]>(sheet, { header: 1, defval: '', raw: false }) as unknown[][]

  // 在前 12 行里找"命中字段最多"的一行当表头，避免被大标题行干扰。
  let headerIndex = -1
  let bestHits = 0
  let headerMap: Record<number, keyof CandidateRow> = {}
  for (let i = 0; i < Math.min(12, grid.length); i++) {
    const map: Record<number, keyof CandidateRow> = {}
    const seen = new Set<keyof CandidateRow>()
    grid[i].forEach((cell, col) => {
      const field = detectField(cellText(cell))
      if (field && !seen.has(field)) {
        map[col] = field
        seen.add(field)
      }
    })
    const hits = Object.keys(map).length
    if (hits > bestHits) {
      bestHits = hits
      headerIndex = i
      headerMap = map
    }
  }

  const rows: CandidateRow[] = []
  const dataStart = headerIndex >= 0 ? headerIndex + 1 : 0
  for (let i = dataStart; i < grid.length; i++) {
    const raw = grid[i]
    const row = emptyRow()
    if (headerIndex >= 0 && bestHits >= 2) {
      // 有可用表头：按列索引取值。
      raw.forEach((cell, col) => {
        const field = headerMap[col]
        if (!field) return
        const text = cellText(cell)
        if (field === 'qty' || field === 'unit_price') {
          row[field] = toNumber(text)
        } else {
          row[field] = text
        }
      })
    } else {
      // 没表头：退化为整行文本，交给文本行解析器兜底。
      const text = raw.map(cellText).filter(Boolean).join(' ')
      if (!text) continue
      Object.assign(row, parseTextLine(text))
    }
    if (row.qty === null && row.unit_price === null && !row.material_name && !row.code) continue
    rows.push(row)
  }

  if (rows.length === 0) warnings.push('未在 Excel 中识别到明细行，请检查表格是否有「材料名称/数量/单价」等列')
  const plainText = grid.map((r) => r.map(cellText).filter(Boolean).join('\t')).filter(Boolean).join('\n')
  return { rows, plainText, warnings }
}

// ---------------------------------------------------------------- PDF

/** PDF：逐页提取文本，再按行解析成候选明细。 */
async function parsePdf(file: File): Promise<ParseResult> {
  const warnings: string[] = []
  const buf = await file.arrayBuffer()
  const doc = await pdfjsLib.getDocument({ data: new Uint8Array(buf) }).promise
  const pageTexts: string[] = []
  for (let p = 1; p <= doc.numPages; p++) {
    const page = await doc.getPage(p)
    const content = await page.getTextContent()
    // 按 text item 的纵坐标分行，尽量还原表格的行结构。
    const lines: { y: number; parts: { x: number; str: string }[] }[] = []
    for (const item of content.items) {
      if (!('str' in item)) continue
      const tx = item.transform
      const x = Number(tx[4]) || 0
      const y = Number(tx[5]) || 0
      const str = String(item.str).trim()
      if (!str) continue
      const line = lines.find((l) => Math.abs(l.y - y) < 3)
      if (line) line.parts.push({ x, str })
      else lines.push({ y, parts: [{ x, str }] })
    }
    const text = lines
      .sort((a, b) => b.y - a.y)
      .map((l) => l.parts.sort((a, b) => a.x - b.x).map((p) => p.str).join(' '))
      .join('\n')
    pageTexts.push(text)
    if (!text.trim()) warnings.push(`PDF 第 ${p} 页没有可提取的文字（可能是扫描件，请改用图片识别和 OCR）`)
  }
  const plainText = pageTexts.join('\n')
  const rows = parseText(plainText)
  if (rows.length === 0) warnings.push('未能从 PDF 文本中识别出明细行，请核对预览文本')
  return { rows, plainText, warnings }
}

// ---------------------------------------------------------------- 图片 OCR

let ocrWorkerPromise: Promise<any> | null = null

/** 懒加载并复用一个中文 OCR worker，避免每张图都重新初始化（初始化约 1-2 秒）。 */
function getOcrWorker(): Promise<any> {
  if (!ocrWorkerPromise) {
    const base = window.location.origin
    ocrWorkerPromise = createWorker('chi_sim', 1, {
      workerPath: `${base}/tesseract/worker.min.js`,
      corePath: `${base}/tesseract/core`,
      langPath: `${base}/tesseract/lang`,
      workerBlobURL: false,
    }).catch((err) => {
      ocrWorkerPromise = null
      throw err
    })
  }
  return ocrWorkerPromise
}

async function parseImage(file: File): Promise<ParseResult> {
  const worker = await getOcrWorker()
  const { data } = await worker.recognize(file)
  const plainText = String(data?.text || '')
  const rows = parseText(plainText)
  const warnings: string[] = []
  if (!plainText.trim()) warnings.push('图片中没有识别到文字，请换用更清晰的图片（建议正对、光线充足、文字大于 12px）')
  else if (rows.length === 0) warnings.push('图片文字已识别，但未能整理成明细行，请对照下方文本手动录入')
  warnings.push('图片识别基于 OCR，可能有误差，请务必逐项核对预览表后再填入')
  return { rows, plainText, warnings }
}

// ---------------------------------------------------------------- 纯文本行解析

/** 把一段文本（来自 PDF 或 OCR）按行解析成候选行。 */
function parseText(text: string): CandidateRow[] {
  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean)
  // 先用"2 个以上空格 / 制表符"切列识别表头；OCR 列距不稳时退回整行解析。
  let colMap: Record<number, keyof CandidateRow> = {}
  let headerIdx = -1
  let bestHits = 0
  for (let i = 0; i < Math.min(10, lines.length); i++) {
    const cells = lines[i].split(/\s{2,}|\t/)
    const map: Record<number, keyof CandidateRow> = {}
    const seen = new Set<keyof CandidateRow>()
    cells.forEach((c, col) => {
      const field = detectField(c)
      if (field && !seen.has(field)) {
        map[col] = field
        seen.add(field)
      }
    })
    const hits = Object.keys(map).length
    if (hits > bestHits) {
      bestHits = hits
      headerIdx = i
      colMap = map
    }
  }

  const rows: CandidateRow[] = []
  const start = headerIdx >= 0 ? headerIdx + 1 : 0
  for (let i = start; i < lines.length; i++) {
    const line = lines[i]
    let row: CandidateRow
    if (headerIdx >= 0 && bestHits >= 2) {
      const cells = line.split(/\s{2,}|\t/)
      row = emptyRow()
      cells.forEach((cell, col) => {
        const field = colMap[col]
        if (!field) return
        if (field === 'qty' || field === 'unit_price') row[field] = toNumber(cell)
        else row[field] = cell.trim()
      })
      // 表头模式下名称列没值，再试整行兜底。
      if (!row.material_name && !row.code) Object.assign(row, parseTextLine(line))
    } else {
      row = parseTextLine(line)
    }
    if (!row.material_name && !row.code && row.qty === null && row.unit_price === null) continue
    rows.push(row)
  }
  return rows
}

/**
 * 单行兜底解析：从一句话里抽出材料名与数字。
 * 约定：最前面连续的非数字文字=材料名；数字按出现顺序取为数量、单价。
 */
function parseTextLine(line: string): CandidateRow {
  const row = emptyRow()
  const cleaned = line.replace(/\|/g, ' ').replace(/,(\d)/g, '$1')
  const nums: { value: number; index: number }[] = []
  const re = /(-?\d+(?:\.\d+)?)/g
  let m: RegExpExecArray | null
  while ((m = re.exec(cleaned)) !== null) {
    nums.push({ value: Number(m[1]), index: m.index })
  }
  if (nums.length >= 1) row.qty = nums[0].value
  if (nums.length >= 2) row.unit_price = nums[1].value

  const firstNumIdx = nums.length ? nums[0].index : cleaned.length
  let name = cleaned.slice(0, firstNumIdx)
    .replace(/^[\d.\-、,;；:：]+/, '')
    .replace(/[（(].*$/, '')
    .trim()
  // 去掉行首序号，如 "1 水泥 100 350"
  name = name.replace(/^\d+\s+/, '').trim()
  row.material_name = name.slice(0, 60)

  const codeMatch = cleaned.match(/(?:编码|编号|code)\s*[:：]?\s*([A-Za-z0-9\-]+)/i)
  if (codeMatch) row.code = codeMatch[1]
  const specMatch = cleaned.match(/[（(]([^）)]{1,40})[）)]/)
  if (specMatch) row.spec = specMatch[1]
  return row
}

// ---------------------------------------------------------------- 统一入口

export async function parseInboundFile(file: File, kind: FileKind): Promise<ParseResult> {
  if (kind === 'excel') return parseExcel(file)
  if (kind === 'pdf') return parsePdf(file)
  if (kind === 'image') return parseImage(file)
  throw new Error(`不支持的文件类型：${kind}`)
}

/** 按扩展名判断文件类型；不支持的类型返回 null。 */
export function detectFileKind(file: File): FileKind | null {
  const name = file.name.toLowerCase()
  if (/\.(xlsx|xls|csv)$/.test(name)) return 'excel'
  if (/\.pdf$/.test(name)) return 'pdf'
  if (/\.(png|jpe?g|bmp|webp|gif)$/.test(name)) return 'image'
  return null
}
