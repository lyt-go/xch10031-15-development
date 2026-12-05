/** 演练补签办理台专用接口：批量补签、成绩改判、排班核验与证明追溯。 */
import { request } from './client'
import type { ActionResult, EntryRow } from '@/data/types'

export type ReissueBoard = {
  batches: EntryRow[]
  certs: EntryRow[]
  corrections: EntryRow[]
  rosters: EntryRow[]
  exercises: { id: number; 演练名称: string; 演练日期: string }[]
}

export type VerifyResult = {
  ok: boolean
  message: string
  cert: EntryRow | null
}

export type CertTrace = {
  cert: EntryRow
  rosters: EntryRow[]
  corrections: EntryRow[]
  superseded_by_chain: EntryRow[]
  supersedes: string | null
}

async function post(path: string, body: unknown): Promise<ActionResult> {
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify(body),
  })
  return (await response.json()) as ActionResult
}

export async function loadBoard(): Promise<ReissueBoard> {
  const response = await request('/api/reissue/board')
  if (!response.ok) throw new Error('补签办理台数据读取失败')
  return (await response.json()) as ReissueBoard
}

export function createBatch(values: Record<string, string>): Promise<ActionResult> {
  return post('/api/reissue/batches', { values })
}

export function prepareItem(batchId: number, member: string, operator: string): Promise<ActionResult> {
  return post(`/api/reissue/batches/${batchId}/prepare`, { member, operator })
}

export function issueItem(batchId: number, member: string, operator: string): Promise<ActionResult> {
  return post(`/api/reissue/batches/${batchId}/issue`, { member, operator })
}

export function fileCorrection(values: Record<string, string>): Promise<ActionResult> {
  return post('/api/reissue/corrections', { values })
}

export function reviewCorrection(id: number, decision: string, operator: string): Promise<ActionResult> {
  return post(`/api/reissue/corrections/${id}/review`, { decision, operator })
}

export function finalizeCorrection(id: number, decision: string, operator: string): Promise<ActionResult> {
  return post(`/api/reissue/corrections/${id}/finalize`, { decision, operator })
}

export async function verifyCert(certNo: string, member: string): Promise<VerifyResult> {
  const query = new URLSearchParams({ cert_no: certNo, member })
  const response = await request(`/api/reissue/verify?${query}`)
  return (await response.json()) as VerifyResult
}

export function registerRoster(values: Record<string, string>): Promise<ActionResult> {
  return post('/api/reissue/rosters', { values })
}

export async function traceCert(certNo: string): Promise<CertTrace> {
  const response = await request(`/api/reissue/certs/${encodeURIComponent(certNo)}/trace`)
  if (!response.ok) throw new Error(`证明号${certNo}不存在`)
  return (await response.json()) as CertTrace
}
