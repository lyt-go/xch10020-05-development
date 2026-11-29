import { request } from './client'

export type BorrowEnvelope<T> = {
  ok: boolean
  message: string
  code: string | null
  data: T
}

export type Permit = {
  id: number
  权限编号: string
  项目ID: number
  项目编号: string
  项目名称: string
  是否离岸: boolean
  授权截止: string
  批准负责人: string
  当前负责人: string
  受理时间: string
  交接记录: { 时间: string; 原负责人: string; 新负责人: string; 交接原因: string }[]
  状态: string
  有效期状态: string
  受影响调卷?: Retrieval[]
}

export type Receipt = {
  id: number
  回执编号: string
  项目ID: number
  项目编号: string
  报告ID: number
  报告编号: string
  归档档案ID: number | null
  借阅人: string
  受理时间: string
  授权截止: string
  是否离岸: boolean
  权限编号: string
  批准负责人: string
  可借章节: string[]
  状态: string
  有效期状态: string
}

export type Retrieval = {
  id: number
  调卷号: string
  回执ID: number
  回执编号: string
  项目ID: number
  项目编号: string
  报告ID: number
  报告编号: string
  借阅人: string
  开卷时间: string
  授权截止: string
  批准负责人: string
  接续负责人: string
  章节清单: string[]
  已取章节: string[]
  未交付章节: string[]
  交付记录: { 章节: string; 交付时间: string }[]
  权限冲突: boolean
  状态: string
  结束时间: string | null
  有效期状态: string
  本次章节?: string
  本次是否重复读取?: boolean
  可否读取?: boolean
  接续提示?: string
}

async function call<T>(path: string, init?: RequestInit): Promise<BorrowEnvelope<T>> {
  const response = await request(path, init)
  return (await response.json()) as BorrowEnvelope<T>
}

export async function listPermits(): Promise<BorrowEnvelope<Permit[]>> {
  return call('/api/borrow/permits')
}

export async function createPermit(values: {
  项目ID?: number
  项目编号?: string
  授权截止: string
  是否离岸: boolean
  授权说明?: string
}): Promise<BorrowEnvelope<Permit>> {
  return call('/api/borrow/permits', { method: 'POST', body: JSON.stringify(values) })
}

export async function handover(
  permitId: number,
  新负责人: string,
  交接原因 = '',
): Promise<BorrowEnvelope<Permit>> {
  return call(`/api/borrow/permits/${permitId}/handover`, {
    method: 'POST',
    body: JSON.stringify({ 新负责人, 交接原因 }),
  })
}

export async function listReceipts(projectId?: number): Promise<BorrowEnvelope<Receipt[]>> {
  const query = projectId !== undefined ? `?project_id=${projectId}` : ''
  return call(`/api/borrow/receipts${query}`)
}

export async function createReceipt(values: {
  项目ID: number
  报告ID: number
  借阅人: string
  可借章节?: string[]
  归档档案ID?: number
}): Promise<BorrowEnvelope<Receipt>> {
  return call('/api/borrow/receipts', { method: 'POST', body: JSON.stringify(values) })
}

export async function listRetrievals(receiptId?: number): Promise<BorrowEnvelope<Retrieval[]>> {
  const query = receiptId !== undefined ? `?receipt_id=${receiptId}` : ''
  return call(`/api/borrow/retrievals${query}`)
}

export async function openRetrieval(values: {
  回执ID: number
  项目ID: number
  报告ID: number
  借阅人?: string
}): Promise<BorrowEnvelope<Retrieval>> {
  return call('/api/borrow/retrievals', { method: 'POST', body: JSON.stringify(values) })
}

export async function readChapter(
  retrievalId: number,
  values: { 章节: string; 项目ID?: number; 报告ID?: number },
): Promise<BorrowEnvelope<Retrieval>> {
  return call(`/api/borrow/retrievals/${retrievalId}/chapters`, {
    method: 'POST',
    body: JSON.stringify(values),
  })
}

export async function closeRetrieval(retrievalId: number): Promise<BorrowEnvelope<Retrieval>> {
  return call(`/api/borrow/retrievals/${retrievalId}/close`, { method: 'POST' })
}
