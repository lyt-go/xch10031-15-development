<template>
  <section class="page" data-module="exercise_reissue">
    <header class="page-head">
      <div>
        <h2>演练补签办理</h2>
        <p class="page-desc">
          教官批量补签演练通过证明；成绩改判经复核确认、教官签最终结果后才生效；
          志愿队伍排班时按证明号核验，同一队员同一场次同一资格只有一份当前可用证明。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="reload" type="button" @click="reload">刷新办理台</button>
      </div>
    </header>

    <p v-if="notice.text" class="notice" :class="notice.ok ? 'ok' : 'bad'" data-testid="notice">
      {{ notice.text }}
    </p>

    <div class="desk-grid">
      <section class="desk-panel">
        <h3>批量补签</h3>
        <form class="inline-form" data-testid="batch-form" @submit.prevent="submitBatch">
          <label>
            <span>指定演练</span>
            <select v-model="batchForm.演练名称" data-testid="batch-exercise" required>
              <option value="" disabled>选择演练</option>
              <option v-for="ex in board.exercises" :key="ex.id" :value="ex.演练名称">
                {{ ex.演练名称 }}（{{ ex.演练日期 }}）
              </option>
            </select>
          </label>
          <label>
            <span>资格项目</span>
            <input v-model="batchForm.资格项目" data-testid="batch-qual" placeholder="如：水泵操作" required />
          </label>
          <label>
            <span>教官</span>
            <input v-model="batchForm.教官" data-testid="batch-instructor" required />
          </label>
          <label>
            <span>复核员</span>
            <input v-model="batchForm.复核员" data-testid="batch-reviewer" required />
          </label>
          <label class="span-2">
            <span>补签队员（顿号分隔，须为参加该项目的队员）</span>
            <input v-model="batchForm.补签队员" data-testid="batch-members" placeholder="如：周林生、钱进山、孙守林" required />
          </label>
          <button class="btn primary" data-testid="batch-submit" type="submit">登记补签批次</button>
        </form>

        <article v-for="batch in board.batches" :key="batch.id" class="batch-card" :data-testid="`batch-${batch.id}`">
          <header class="batch-head">
            <strong>{{ batch.批次号 }}</strong>
            <span>{{ batch.演练名称 }} · {{ batch.资格项目 }}</span>
            <span class="badge" :data-status="batch.status">{{ batch.status }}</span>
          </header>
          <p class="batch-meta">教官：{{ batch.教官 }} ｜ 复核员：{{ batch.复核员 }}</p>
          <table class="data-table">
            <thead>
              <tr><th>队员</th><th>条目状态</th><th>旧证明号</th><th>新证明号</th><th>办理</th></tr>
            </thead>
            <tbody>
              <tr v-for="item in batchItems(batch)" :key="item.队员" :data-testid="`item-${batch.id}-${item.队员}`">
                <td>{{ item.队员 }}</td>
                <td><span class="badge" :data-status="item.状态">{{ item.状态 }}</span></td>
                <td>{{ item.旧证明号 }}</td>
                <td>{{ item.新证明号 }}</td>
                <td class="row-actions">
                  <button
                    v-if="item.状态 === '待准备'"
                    class="link" type="button"
                    :data-testid="`prepare-${batch.id}-${item.队员}`"
                    @click="act(() => prepareItem(batch.id, item.队员, batchForm.教官))"
                  >补签准备</button>
                  <button
                    v-if="item.状态 === '已准备'"
                    class="link" type="button"
                    :data-testid="`issue-${batch.id}-${item.队员}`"
                    @click="act(() => issueItem(batch.id, item.队员, batchForm.教官))"
                  >签发补签</button>
                </td>
              </tr>
            </tbody>
          </table>
        </article>
      </section>

      <section class="desk-panel">
        <h3>成绩改判</h3>
        <form class="inline-form" data-testid="correction-form" @submit.prevent="submitCorrection">
          <label>
            <span>队员</span>
            <input v-model="correctionForm.队员" data-testid="corr-member" required />
          </label>
          <label>
            <span>演练名称</span>
            <select v-model="correctionForm.演练名称" data-testid="corr-exercise" required>
              <option value="" disabled>选择演练</option>
              <option v-for="ex in board.exercises" :key="ex.id" :value="ex.演练名称">{{ ex.演练名称 }}</option>
            </select>
          </label>
          <label>
            <span>资格项目</span>
            <input v-model="correctionForm.资格项目" data-testid="corr-qual" required />
          </label>
          <label>
            <span>改判成绩</span>
            <select v-model="correctionForm.改判成绩" data-testid="corr-grade" required>
              <option value="" disabled>选择成绩</option>
              <option>优秀</option><option>良好</option><option>合格</option><option>不合格</option>
            </select>
          </label>
          <label>
            <span>经办教官</span>
            <input v-model="correctionForm.经办教官" data-testid="corr-instructor" required />
          </label>
          <label>
            <span>复核员</span>
            <input v-model="correctionForm.复核员" data-testid="corr-reviewer" required />
          </label>
          <label class="span-2">
            <span>改判事由</span>
            <input v-model="correctionForm.备注说明" data-testid="corr-note" placeholder="如：复核演练录像发现操作超时" />
          </label>
          <button class="btn primary" data-testid="corr-submit" type="submit">发起成绩改判</button>
        </form>

        <table class="data-table">
          <thead>
            <tr><th>改判单号</th><th>队员</th><th>原成绩</th><th>改判成绩</th><th>原证明号</th><th>状态</th><th>经办</th></tr>
          </thead>
          <tbody>
            <tr v-for="corr in board.corrections" :key="corr.id" :data-testid="`corr-${corr.id}`">
              <td>{{ corr.改判单号 }}</td>
              <td>{{ corr.队员 }}</td>
              <td>{{ corr.原成绩 }}</td>
              <td>{{ corr.改判成绩 }}</td>
              <td>{{ corr.原证明号 }}</td>
              <td><span class="badge" :data-status="corr.status">{{ corr.status }}</span></td>
              <td class="row-actions">
                <template v-if="corr.status === '待复核确认' || corr.status === '确认暂扣'">
                  <button class="link" type="button" :data-testid="`review-ok-${corr.id}`"
                    @click="act(() => reviewCorrection(corr.id, '确认', String(corr.复核员)))">复核确认</button>
                  <button v-if="corr.status === '待复核确认'" class="link" type="button" :data-testid="`review-hold-${corr.id}`"
                    @click="act(() => reviewCorrection(corr.id, '暂扣', String(corr.复核员)))">暂扣确认</button>
                </template>
                <template v-if="corr.status === '待教官签发'">
                  <button class="link" type="button" :data-testid="`final-sign-${corr.id}`"
                    @click="act(() => finalizeCorrection(corr.id, '签发', String(corr.经办教官)))">教官签发</button>
                  <button class="link" type="button" :data-testid="`final-reject-${corr.id}`"
                    @click="act(() => finalizeCorrection(corr.id, '驳回', String(corr.经办教官)))">教官驳回</button>
                </template>
                <span v-if="corr.status === '已生效' || corr.status === '已驳回'" class="muted">已办结</span>
              </td>
            </tr>
            <tr v-if="!board.corrections.length">
              <td colspan="7" class="empty-state">暂无改判单</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section class="desk-panel">
        <h3>志愿值班排班</h3>
        <form class="inline-form" data-testid="verify-form" @submit.prevent="submitVerify">
          <label>
            <span>证明号</span>
            <input v-model="verifyForm.certNo" data-testid="verify-cert" placeholder="凭条上的证明号" required />
          </label>
          <label>
            <span>队员</span>
            <input v-model="verifyForm.member" data-testid="verify-member" required />
          </label>
          <button class="btn" data-testid="verify-submit" type="submit">排班席核验</button>
        </form>
        <p v-if="verifyResult" class="notice" :class="verifyResult.ok ? 'ok' : 'bad'" data-testid="verify-result">
          {{ verifyResult.message }}
        </p>

        <form class="inline-form" data-testid="roster-form" @submit.prevent="submitRoster">
          <label>
            <span>班次编号</span>
            <input v-model="rosterForm.班次编号" data-testid="roster-shift" placeholder="如：SHIFT-2026-1205" required />
          </label>
          <label>
            <span>志愿队伍</span>
            <input v-model="rosterForm.志愿队伍" data-testid="roster-team" required />
          </label>
          <label>
            <span>队员</span>
            <input v-model="rosterForm.队员" data-testid="roster-member" required />
          </label>
          <label>
            <span>证明号</span>
            <input v-model="rosterForm.证明号" data-testid="roster-cert" required />
          </label>
          <label>
            <span>排班责任</span>
            <input v-model="rosterForm.排班责任" data-testid="roster-leader" required />
          </label>
          <label>
            <span>班次日期</span>
            <input v-model="rosterForm.班次日期" data-testid="roster-date" type="date" required />
          </label>
          <button class="btn primary" data-testid="roster-submit" type="submit">登记排班</button>
        </form>

        <table class="data-table">
          <thead>
            <tr><th>班次编号</th><th>队员</th><th>证明号</th><th>使用时成绩</th><th>排班责任</th><th>状态</th></tr>
          </thead>
          <tbody>
            <tr v-for="roster in board.rosters" :key="roster.id" :data-testid="`roster-${roster.id}`">
              <td>{{ roster.班次编号 }}</td>
              <td>{{ roster.队员 }}</td>
              <td>
                <button class="link" type="button" @click="showTrace(String(roster.证明号))">{{ roster.证明号 }}</button>
              </td>
              <td>{{ roster.使用时成绩 }}</td>
              <td>{{ roster.排班责任 }}</td>
              <td><span class="badge" :data-status="roster.status">{{ roster.status }}</span></td>
            </tr>
            <tr v-if="!board.rosters.length">
              <td colspan="6" class="empty-state">暂无排班记录</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section class="desk-panel">
        <h3>证明台账与追溯</h3>
        <table class="data-table">
          <thead>
            <tr><th>证明号</th><th>队员</th><th>资格项目</th><th>成绩</th><th>来源</th><th>状态</th></tr>
          </thead>
          <tbody>
            <tr v-for="cert in board.certs" :key="cert.id" :data-testid="`cert-${cert.id}`">
              <td>
                <button class="link" type="button" :data-testid="`trace-${cert.证明号}`" @click="showTrace(String(cert.证明号))">
                  {{ cert.证明号 }}
                </button>
              </td>
              <td>{{ cert.队员 }}</td>
              <td>{{ cert.资格项目 }}</td>
              <td>{{ cert.成绩 }}</td>
              <td>{{ cert.来源 }}</td>
              <td><span class="badge" :data-status="cert.status">{{ cert.status }}</span></td>
            </tr>
          </tbody>
        </table>

        <div v-if="trace" class="trace-box" data-testid="trace-box">
          <h4>证明号 {{ trace.cert.证明号 }} 追溯</h4>
          <dl class="trace-grid">
            <dt>当前状态</dt><dd>{{ trace.cert.status }}</dd>
            <dt>队员 / 资格</dt><dd>{{ trace.cert.队员 }} · {{ trace.cert.资格项目 }}</dd>
            <dt>成绩（生效）</dt><dd>{{ trace.cert.成绩 }}</dd>
            <dt>来源</dt><dd>{{ trace.cert.来源 }}</dd>
            <dt v-if="trace.supersedes">取代的旧证</dt><dd v-if="trace.supersedes">{{ trace.supersedes }}</dd>
          </dl>
          <div v-if="trace.superseded_by_chain.length" class="trace-section">
            <h5>仍有效的后续证明</h5>
            <p v-for="cert in trace.superseded_by_chain" :key="cert.id">
              {{ cert.证明号 }}（{{ cert.status }}，{{ cert.来源 }}，成绩「{{ cert.成绩 }}」）
            </p>
          </div>
          <div v-if="trace.rosters.length" class="trace-section">
            <h5>使用该证明的班次</h5>
            <p v-for="roster in trace.rosters" :key="roster.id">
              {{ roster.班次编号 }}（{{ roster.status }}）：使用时成绩「{{ roster.使用时成绩 }}」，排班责任 {{ roster.排班责任 }}
            </p>
          </div>
          <div v-if="trace.corrections.length" class="trace-section">
            <h5>相关成绩改判</h5>
            <p v-for="corr in trace.corrections" :key="corr.id">
              {{ corr.改判单号 }}（{{ corr.status }}）：「{{ corr.原成绩 }}」→「{{ corr.改判成绩 }}」，
              经办教官 {{ corr.经办教官 }}，复核员 {{ corr.复核员 }}
            </p>
          </div>
          <div v-if="auditRows(trace.cert).length" class="trace-section">
            <h5>经办留痕</h5>
            <p v-for="(row, idx) in auditRows(trace.cert)" :key="idx">
              {{ row.时间 }} ｜ {{ row.经办 }} ｜ {{ row.动作 }} ｜ {{ row.说明 }}
            </p>
          </div>
        </div>
      </section>
    </div>

    <footer class="page-foot">
      <span>补签批次 {{ board.batches.length }} ｜ 证明 {{ board.certs.length }} ｜ 改判单 {{ board.corrections.length }} ｜ 排班 {{ board.rosters.length }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import {
  createBatch,
  fileCorrection,
  finalizeCorrection,
  issueItem,
  loadBoard,
  prepareItem,
  registerRoster,
  reviewCorrection,
  traceCert,
  verifyCert,
} from '@/api/reissue'
import type { ActionResult, EntryRow } from '@/data/types'
import type { CertTrace, ReissueBoard, VerifyResult } from '@/api/reissue'

const board = ref<ReissueBoard>({ batches: [], certs: [], corrections: [], rosters: [], exercises: [] })
const notice = ref({ ok: true, text: '' })
const verifyResult = ref<VerifyResult | null>(null)
const trace = ref<CertTrace | null>(null)

const batchForm = reactive({ 演练名称: '', 资格项目: '水泵操作', 教官: '孙救火', 复核员: '吴复核', 补签队员: '' })
const correctionForm = reactive({ 队员: '', 演练名称: '', 资格项目: '水泵操作', 改判成绩: '', 经办教官: '孙救火', 复核员: '吴复核', 备注说明: '' })
const verifyForm = reactive({ certNo: '', member: '' })
const rosterForm = reactive({ 班次编号: '', 志愿队伍: '北山志愿护林队', 队员: '', 证明号: '', 排班责任: '赵护林', 班次日期: '2026-12-05' })

type BatchItem = { 队员: string; 状态: string; 旧证明号: string; 新证明号: string }

function batchItems(batch: EntryRow): BatchItem[] {
  return (batch.items as unknown as BatchItem[]) ?? []
}

function auditRows(row: EntryRow): { 时间: string; 经办: string; 动作: string; 说明: string }[] {
  return (row._audit as unknown as { 时间: string; 经办: string; 动作: string; 说明: string }[]) ?? []
}

async function act(fn: () => Promise<ActionResult>) {
  try {
    const result = await fn()
    notice.value = { ok: result.ok, text: result.message }
    await reload()
  } catch (error) {
    notice.value = { ok: false, text: error instanceof Error ? error.message : '操作失败' }
  }
}

async function submitBatch() {
  await act(() => createBatch({ ...batchForm }))
}

async function submitCorrection() {
  await act(() => fileCorrection({ ...correctionForm }))
}

async function submitVerify() {
  try {
    verifyResult.value = await verifyCert(verifyForm.certNo, verifyForm.member)
  } catch (error) {
    verifyResult.value = { ok: false, message: error instanceof Error ? error.message : '核验失败', cert: null }
  }
}

async function submitRoster() {
  await act(() => registerRoster({ ...rosterForm }))
}

async function showTrace(certNo: string) {
  try {
    trace.value = await traceCert(certNo)
  } catch (error) {
    notice.value = { ok: false, text: error instanceof Error ? error.message : '追溯失败' }
  }
}

async function reload() {
  board.value = await loadBoard()
}

onMounted(reload)
</script>

<style scoped>
.desk-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(430px, 1fr));
  gap: 16px;
}
.desk-panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px 16px;
  overflow-x: auto;
}
.desk-panel h3 {
  margin: 0 0 10px;
  font-size: 16px;
}
.inline-form {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px 12px;
  padding: 10px;
  margin-bottom: 12px;
  border: 1px dashed var(--border);
  border-radius: 8px;
  align-items: end;
}
.inline-form label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--muted);
}
.inline-form .span-2 {
  grid-column: span 2;
}
.inline-form input,
.inline-form select {
  font: inherit;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 7px 9px;
}
.notice {
  padding: 9px 12px;
  border-radius: 8px;
  font-size: 13px;
}
.notice.ok {
  background: #e7f4ea;
  border: 1px solid #b7dcc0;
  color: #1d6b35;
}
.notice.bad {
  background: #fbeae8;
  border: 1px solid #eec5c0;
  color: #b42318;
}
.batch-card {
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 12px;
  margin-bottom: 10px;
}
.batch-head {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
}
.batch-meta {
  color: var(--muted);
  font-size: 12px;
  margin: 4px 0 8px;
}
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  background: #eef2f6;
  color: #475569;
  white-space: nowrap;
}
.badge[data-status='有效'],
.badge[data-status='已核验'],
.badge[data-status='已完成'],
.badge[data-status='已签发'],
.badge[data-status='已生效'] {
  background: #e7f4ea;
  color: #1d6b35;
}
.badge[data-status='改判待确认'],
.badge[data-status='确认暂扣'],
.badge[data-status='待复核确认'],
.badge[data-status='待教官签发'],
.badge[data-status='部分完成'],
.badge[data-status='已准备'] {
  background: #fdf3e3;
  color: #9a5b13;
}
.badge[data-status='已拒收'],
.badge[data-status='已改判作废'] {
  background: #fbeae8;
  color: #b42318;
}
.muted {
  color: var(--muted);
  font-size: 12px;
}
.trace-box {
  margin-top: 12px;
  border-top: 1px solid var(--border);
  padding-top: 10px;
}
.trace-box h4 {
  margin: 0 0 8px;
}
.trace-box h5 {
  margin: 10px 0 4px;
  font-size: 13px;
}
.trace-box p {
  margin: 2px 0;
  font-size: 13px;
}
.trace-grid {
  display: grid;
  grid-template-columns: 110px 1fr;
  gap: 4px 10px;
  margin: 0;
}
.trace-grid dt {
  color: var(--muted);
  font-size: 12px;
}
.trace-grid dd {
  margin: 0;
  font-size: 13px;
}
@media (max-width: 720px) {
  .inline-form {
    grid-template-columns: 1fr;
  }
  .inline-form .span-2 {
    grid-column: span 1;
  }
}
</style>
