/**
 * 材料智能匹配。
 *
 * 把解析出的 CandidateRow（材料名/编码/规格）与材料库选项做匹配，
 * 返回最可能的材料及置信度。仅做"建议"，最终由用户在预览表里确认/改选。
 *
 * 匹配优先级（高到低）：
 * 1. 编码完全一致 —— 置信度最高
 * 2. 名称完全一致
 * 3. 名称/编码互相包含
 * 4. 编辑距离相似度（容忍 OCR 个别错字、括号空格差异）
 */
import type { MaterialOption } from '../api'
import type { CandidateRow } from './parseInboundFile'

export interface MatchSuggestion {
  material: MaterialOption | null
  /** 0~1，越大越可信；用于预览表里给低置信度行标黄提示人工核对。 */
  score: number
  /** 命中方式，便于界面提示用户为什么这么匹配。 */
  reason: '编码精确' | '名称精确' | '名称包含' | '模糊匹配' | '未匹配'
}

function norm(s: unknown): string {
  return String(s ?? '')
    .replace(/[\s\u3000]+/g, '')
    .replace(/[（）()【】\[\]，,。.、_\-—:：*×]/g, '')
    .toLowerCase()
}

/** 编辑距离（Levenshtein），用于模糊容错。 */
function editDistance(a: string, b: string): number {
  if (a === b) return 0
  if (!a.length) return b.length
  if (!b.length) return a.length
  let prev = Array.from({ length: b.length + 1 }, (_, i) => i)
  for (let i = 1; i <= a.length; i++) {
    const cur = [i]
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1
      cur[j] = Math.min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
    }
    prev = cur
  }
  return prev[b.length]
}

function similarity(a: string, b: string): number {
  if (!a || !b) return 0
  const maxLen = Math.max(a.length, b.length)
  return Math.max(0, 1 - editDistance(a, b) / maxLen)
}

/** 对单行候选匹配最佳材料。 */
export function matchMaterial(row: CandidateRow, options: MaterialOption[]): MatchSuggestion {
  const code = norm(row.code)
  const name = norm(row.material_name)
  if (!code && !name) return { material: null, score: 0, reason: '未匹配' }

  // 1. 编码精确
  if (code) {
    const hit = options.find((m) => norm(m.code) === code)
    if (hit) return { material: hit, score: 1, reason: '编码精确' }
  }

  // 2. 名称精确
  if (name) {
    const hit = options.find((m) => norm(m.name) === name || norm(m.label) === name)
    if (hit) return { material: hit, score: 0.98, reason: '名称精确' }
  }

  // 3. 包含匹配（材料名里含库名，或库名里含材料名）；长名字优先，避免"钢管"误配"镀锌钢管"
  const contains: { m: MaterialOption; score: number }[] = []
  for (const m of options) {
    const mn = norm(m.name)
    const mc = norm(m.code)
    if (!mn) continue
    if (name && (name.includes(mn) || mn.includes(name))) {
      contains.push({ m, score: 0.85 + 0.1 * (Math.min(name.length, mn.length) / Math.max(name.length, mn.length)) })
    } else if (code && mc && (code.includes(mc) || mc.includes(code))) {
      contains.push({ m, score: 0.8 })
    }
  }
  if (contains.length) {
    contains.sort((a, b) => b.score - a.score)
    return { material: contains[0].m, score: contains[0].score, reason: '名称包含' }
  }

  // 4. 模糊相似度：材料名与库名/编码逐一比对，取最高分，低于阈值则不匹配
  if (name) {
    let best: MaterialOption | null = null
    let bestScore = 0
    for (const m of options) {
      const s = Math.max(similarity(name, norm(m.name)), similarity(name, norm(m.code)))
      if (s > bestScore) {
        bestScore = s
        best = m
      }
    }
    if (best && bestScore >= 0.6) return { material: best, score: bestScore, reason: '模糊匹配' }
  }

  return { material: null, score: 0, reason: '未匹配' }
}
