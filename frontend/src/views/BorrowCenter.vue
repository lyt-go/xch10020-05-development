<template>
  <section class="page borrow-page" data-module="borrow_center">
    <header class="page-head">
      <div>
        <h2>报告借阅与调卷</h2>
        <p class="page-desc">
          按项目身份、授权期限与报告借阅回执核对下载资格；回执限定归档所指项目与报告，同编号项目不得互相调卷。
        </p>
      </div>
      <div class="page-actions">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          class="btn"
          :class="{ primary: activeTab === tab.key }"
          type="button"
          :data-testid="`tab-${tab.key}`"
          @click="switchTab(tab.key)"
        >
          {{ tab.label }}
        </button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" data-testid="borrow-error">{{ errorMessage }}</p>
    <p v-if="successMessage" class="success-text" data-testid="borrow-success">{{ successMessage }}</p>

    <!-- ---------------------------------------------------------- 借阅权限 -->
    <div v-if="activeTab === 'permits'">
      <form class="filter-bar borrow-form" @submit.prevent="submitPermit">
        <label class="filter-item">
          <span>项目ID</span>
          <input v-model.number="permitForm.项目ID" data-testid="permit-project-id" type="number" required />
        </label>
        <label class="filter-item">
          <span>授权截止</span>
          <input v-model="permitForm.授权截止" data-testid="permit-deadline" type="datetime-local" required />
        </label>
        <label class="filter-item checkbox">
          <input v-model="permitForm.是否离岸" data-testid="permit-offshore" type="checkbox" />
          <span>离岸项目（一次借阅有效到当日17:00）</span>
        </label>
        <label class="filter-item">
          <span>授权说明</span>
          <input v-model="permitForm.授权说明" data-testid="permit-note" />
        </label>
        <button class="btn primary" data-testid="permit-submit" type="submit">建立借阅权限</button>
      </form>

      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr>
            <th>权限编号</th><th>项目ID</th><th>项目编号</th><th>项目名称</th>
            <th>离岸</th><th>授权截止</th><th>批准负责人</th><th>当前负责人</th>
            <th>有效期</th><th>交接记录</th><th>负责人交接</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="permit in permits" :key="permit.id" :data-testid="`permit-row-${permit.id}`">
            <td>{{ permit.权限编号 }}</td>
            <td>{{ permit.项目ID }}</td>
            <td>{{ permit.项目编号 }}</td>
            <td>{{ permit.项目名称 }}</td>
            <td>{{ permit.是否离岸 ? '是' : '否' }}</td>
            <td>{{ permit.授权截止 }}</td>
            <td>{{ permit.批准负责人 }}</td>
            <td>{{ permit.当前负责人 }}</td>
            <td :class="{ expired: permit.有效期状态 === '已过期' }">{{ permit.有效期状态 }}</td>
            <td>
              <span v-if="!permit.交接记录.length">—</span>
              <ol v-else class="handover-list">
                <li v-for="(item, index) in permit.交接记录" :key="index">
                  {{ item.时间 }} {{ item.原负责人 }} → {{ item.新负责人 }}
                </li>
              </ol>
            </td>
            <td class="row-actions">
              <button class="link" type="button" :data-testid="`handover-${permit.id}`" @click="openHandover(permit)">
                负责人交接
              </button>
            </td>
          </tr>
          <tr v-if="!permits.length">
            <td colspan="11" class="empty-state">暂无项目借阅权限，先按项目身份建立授权</td>
          </tr>
        </tbody>
      </table></div>
    </div>

    <!-- ------------------------------------------------------------ 回执 -->
    <div v-if="activeTab === 'receipts'">
      <form class="filter-bar borrow-form" @submit.prevent="submitReceipt">
        <label class="filter-item">
          <span>项目ID</span>
          <input v-model.number="receiptForm.项目ID" data-testid="receipt-project-id" type="number" required />
        </label>
        <label class="filter-item">
          <span>报告ID</span>
          <input v-model.number="receiptForm.报告ID" data-testid="receipt-report-id" type="number" required />
        </label>
        <label class="filter-item">
          <span>借阅人</span>
          <input v-model="receiptForm.借阅人" data-testid="receipt-borrower" required />
        </label>
        <label class="filter-item">
          <span>可借章节（逗号分隔，留空取报告登记章节）</span>
          <input v-model="receiptForm.可借章节" data-testid="receipt-chapters" placeholder="第1章,第2章" />
        </label>
        <label class="filter-item">
          <span>归档档案ID（可选）</span>
          <input v-model.number="receiptForm.归档档案ID" data-testid="receipt-archive" type="number" />
        </label>
        <button class="btn primary" data-testid="receipt-submit" type="submit">签发借阅回执</button>
      </form>

      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr>
            <th>回执编号</th><th>项目ID</th><th>项目编号</th><th>报告ID</th><th>报告编号</th>
            <th>借阅人</th><th>受理时间</th><th>授权截止</th><th>离岸</th><th>可借章节</th><th>有效期</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="receipt in receipts" :key="receipt.id" :data-testid="`receipt-row-${receipt.id}`">
            <td>{{ receipt.回执编号 }}</td>
            <td>{{ receipt.项目ID }}</td>
            <td>{{ receipt.项目编号 }}</td>
            <td>{{ receipt.报告ID }}</td>
            <td>{{ receipt.报告编号 }}</td>
            <td>{{ receipt.借阅人 }}</td>
            <td>{{ receipt.受理时间 }}</td>
            <td>{{ receipt.授权截止 }}</td>
            <td>{{ receipt.是否离岸 ? '是' : '否' }}</td>
            <td>{{ receipt.可借章节.join('、') }}</td>
            <td :class="{ expired: receipt.有效期状态 === '已过期' }">
              {{ receipt.有效期状态 }}
              <small v-if="receipt.有效期状态 === '已过期'">（原受理时间与报告身份仍可查）</small>
            </td>
          </tr>
          <tr v-if="!receipts.length">
            <td colspan="11" class="empty-state">暂无报告借阅回执</td>
          </tr>
        </tbody>
      </table></div>
    </div>

    <!-- ------------------------------------------------------------ 调卷 -->
    <div v-if="activeTab === 'retrievals'">
      <form class="filter-bar borrow-form" @submit.prevent="submitRetrieval">
        <label class="filter-item">
          <span>回执ID</span>
          <input v-model.number="retrievalForm.回执ID" data-testid="retrieval-receipt-id" type="number" required />
        </label>
        <label class="filter-item">
          <span>项目ID</span>
          <input v-model.number="retrievalForm.项目ID" data-testid="retrieval-project-id" type="number" required />
        </label>
        <label class="filter-item">
          <span>报告ID</span>
          <input v-model.number="retrievalForm.报告ID" data-testid="retrieval-report-id" type="number" required />
        </label>
        <label class="filter-item">
          <span>借阅人</span>
          <input v-model="retrievalForm.借阅人" data-testid="retrieval-reader" />
        </label>
        <button class="btn primary" data-testid="retrieval-open" type="submit">开启调卷</button>
      </form>

      <div v-for="retrieval in retrievals" :key="retrieval.id" class="retrieval-card"
           :data-testid="`retrieval-card-${retrieval.id}`">
        <header class="retrieval-head">
          <strong>{{ retrieval.调卷号 }}</strong>
          <span class="tag" :class="{ expired: retrieval.有效期状态 === '已过期' }">{{ retrieval.有效期状态 }}</span>
          <span class="tag">{{ retrieval.状态 }}</span>
          <span v-if="retrieval.权限冲突" class="tag conflict" data-testid="conflict-tag">权限交接冲突</span>
        </header>
        <p class="retrieval-meta">
          回执 {{ retrieval.回执编号 }} ｜ 项目 {{ retrieval.项目编号 }}（ID {{ retrieval.项目ID }}）｜
          报告 {{ retrieval.报告编号 }}（ID {{ retrieval.报告ID }}）｜ 开卷 {{ retrieval.开卷时间 }} ｜
          授权截止 {{ retrieval.授权截止 }}
        </p>
        <p class="retrieval-meta">
          批准负责人：<strong>{{ retrieval.批准负责人 }}</strong> ｜
          接续负责人：<strong>{{ retrieval.接续负责人 }}</strong>
        </p>
        <p v-if="retrieval.接续提示" class="handover-hint" data-testid="handover-hint">{{ retrieval.接续提示 }}</p>
        <div class="chapter-grid">
          <div>
            <h4>已取得章节（{{ retrieval.已取章节.length }}）</h4>
            <ul class="chapter-list delivered">
              <li v-for="chapter in retrieval.已取章节" :key="chapter">{{ chapter }}</li>
              <li v-if="!retrieval.已取章节.length" class="empty-state">尚无已取章节</li>
            </ul>
          </div>
          <div>
            <h4>未交付章节（{{ retrieval.未交付章节.length }}）</h4>
            <ul class="chapter-list pending">
              <li v-for="chapter in retrieval.未交付章节" :key="chapter">
                <span>{{ chapter }}</span>
                <button
                  class="link"
                  type="button"
                  :disabled="retrieval.状态 !== '调卷中' || retrieval.有效期状态 === '已过期'"
                  :data-testid="`read-${retrieval.id}-${chapter}`"
                  @click="read(retrieval, chapter)"
                >
                  核对读取
                </button>
              </li>
              <li v-if="!retrieval.未交付章节.length" class="empty-state">全部章节已交付</li>
            </ul>
          </div>
        </div>
        <div class="retrieval-foot">
          <button
            v-if="retrieval.状态 === '调卷中'"
            class="btn"
            type="button"
            :data-testid="`close-${retrieval.id}`"
            @click="close(retrieval.id)"
          >
            结束调卷（已取章节记录保留）
          </button>
        </div>
      </div>
      <p v-if="!retrievals.length" class="empty-state">暂无调卷请求</p>
    </div>

    <!-- ---------------------------------------------------------- 交接弹窗 -->
    <div v-if="handoverTarget" class="modal-backdrop" data-testid="handover-modal">
      <form class="modal" @submit.prevent="submitHandover">
        <h3>负责人交接：{{ handoverTarget.权限编号 }}</h3>
        <p class="retrieval-meta">
          项目 {{ handoverTarget.项目编号 }} ｜ 现任负责人 {{ handoverTarget.当前负责人 }}
        </p>
        <label class="create-field">
          <span>新负责人</span>
          <input v-model="handoverForm.新负责人" data-testid="handover-owner" required />
        </label>
        <label class="create-field">
          <span>交接原因</span>
          <input v-model="handoverForm.交接原因" data-testid="handover-reason" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="handoverTarget = null">取消</button>
          <button class="btn primary" data-testid="handover-submit" type="submit">确认交接</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  closeRetrieval,
  createPermit,
  createReceipt,
  handover,
  listPermits,
  listReceipts,
  listRetrievals,
  openRetrieval,
  readChapter,
} from '@/api/borrow-service'
import type { Permit, Receipt, Retrieval } from '@/api/borrow-service'

const tabs = [
  { key: 'permits', label: '项目借阅权限' },
  { key: 'receipts', label: '报告借阅回执' },
  { key: 'retrievals', label: '调卷下载' },
] as const
type TabKey = (typeof tabs)[number]['key']

const activeTab = ref<TabKey>('permits')
const errorMessage = ref('')
const successMessage = ref('')

const permits = ref<Permit[]>([])
const receipts = ref<Receipt[]>([])
const retrievals = ref<Retrieval[]>([])

const permitForm = ref({ 项目ID: undefined as number | undefined, 授权截止: '', 是否离岸: false, 授权说明: '' })
const receiptForm = ref({
  项目ID: undefined as number | undefined,
  报告ID: undefined as number | undefined,
  借阅人: '',
  可借章节: '',
  归档档案ID: undefined as number | undefined,
})
const retrievalForm = ref({
  回执ID: undefined as number | undefined,
  项目ID: undefined as number | undefined,
  报告ID: undefined as number | undefined,
  借阅人: '',
})

const handoverTarget = ref<Permit | null>(null)
const handoverForm = ref({ 新负责人: '', 交接原因: '' })

function flash(ok: boolean, message: string) {
  errorMessage.value = ok ? '' : message
  successMessage.value = ok ? message : ''
}

async function loadPermits() {
  const result = await listPermits()
  if (result.ok && Array.isArray(result.data)) permits.value = result.data
}
async function loadReceipts() {
  const result = await listReceipts()
  if (result.ok && Array.isArray(result.data)) receipts.value = result.data
}
async function loadRetrievals() {
  const result = await listRetrievals()
  if (result.ok && Array.isArray(result.data)) retrievals.value = result.data
}

async function switchTab(key: TabKey) {
  activeTab.value = key
  errorMessage.value = ''
  successMessage.value = ''
  if (key === 'permits') await loadPermits()
  if (key === 'receipts') await loadReceipts()
  if (key === 'retrievals') await loadRetrievals()
}

async function submitPermit() {
  const result = await createPermit({
    项目ID: permitForm.value.项目ID,
    授权截止: permitForm.value.授权截止,
    是否离岸: permitForm.value.是否离岸,
    授权说明: permitForm.value.授权说明,
  })
  if (!result.ok) {
    flash(false, result.message)
    return
  }
  flash(true, `已建立借阅权限 ${result.data?.权限编号}`)
  permitForm.value = { 项目ID: undefined, 授权截止: '', 是否离岸: false, 授权说明: '' }
  await loadPermits()
}

async function submitReceipt() {
  const chapters = receiptForm.value.可借章节
    .split(/[,，、;；]/)
    .map((item) => item.trim())
    .filter(Boolean)
  const result = await createReceipt({
    项目ID: Number(receiptForm.value.项目ID),
    报告ID: Number(receiptForm.value.报告ID),
    借阅人: receiptForm.value.借阅人,
    可借章节: chapters,
    归档档案ID: receiptForm.value.归档档案ID,
  })
  if (!result.ok) {
    flash(false, result.message)
    return
  }
  flash(true, `已签发报告借阅回执 ${result.data?.回执编号}`)
  await loadReceipts()
}

async function submitRetrieval() {
  const result = await openRetrieval({
    回执ID: Number(retrievalForm.value.回执ID),
    项目ID: Number(retrievalForm.value.项目ID),
    报告ID: Number(retrievalForm.value.报告ID),
    借阅人: retrievalForm.value.借阅人,
  })
  if (!result.ok) {
    flash(false, result.message)
    return
  }
  flash(true, `调卷 ${result.data?.调卷号} 已开启`)
  await loadRetrievals()
}

function openHandover(permit: Permit) {
  handoverTarget.value = permit
  handoverForm.value = { 新负责人: '', 交接原因: '' }
}

async function submitHandover() {
  if (!handoverTarget.value) return
  const result = await handover(
    handoverTarget.value.id,
    handoverForm.value.新负责人,
    handoverForm.value.交接原因,
  )
  if (!result.ok) {
    flash(false, result.message)
    return
  }
  const affected = result.data?.受影响调卷?.length ?? 0
  flash(true, `负责人已交接为 ${handoverForm.value.新负责人}，在途调卷 ${affected} 条已标记接续`)
  handoverTarget.value = null
  await Promise.all([loadPermits(), loadRetrievals()])
}

async function read(retrieval: Retrieval, chapter: string) {
  const result = await readChapter(retrieval.id, { 章节: chapter })
  if (!result.ok) {
    flash(false, result.message)
    return
  }
  flash(true, result.data?.接续提示 ?? `${chapter} 读取成功`)
  await loadRetrievals()
}

async function close(id: number) {
  const result = await closeRetrieval(id)
  if (!result.ok) {
    flash(false, result.message)
    return
  }
  flash(true, '调卷已结束，已取章节记录保留')
  await loadRetrievals()
}

onMounted(loadPermits)
</script>
