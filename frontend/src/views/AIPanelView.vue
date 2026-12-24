<script setup lang="ts">
import { onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import MarkdownIt from 'markdown-it'
import { ElMessage } from 'element-plus'
import { http } from '@/api/client'
import { streamSSE } from '@/api/sse'
import BranchTreeNode from '@/components/BranchTreeNode.vue'
import type {
  Branch,
  CachedSummaries,
  Chapter,
  Character,
  CharacterAnalysis,
  CharacterAnalysisHistoryItem,
  UsageInfo,
} from '@/types'

interface SummaryResult {
  summary: string
  key_turning_points?: string[]
  foreshadowing?: string[]
  characters_involved?: string[]
  next_hint?: string
}

const route = useRoute()
const bookId = computed(() => route.params.id as string)
const md = new MarkdownIt({ html: false, linkify: true })

function usageText(u: UsageInfo) {
  return `本次用量：输入 ${u.prompt_tokens} · 输出 ${u.completion_tokens} · 合计 ${u.total_tokens} tokens`
}

const activeTab = ref('summary')

// 章节
const chapters = ref<Chapter[]>([])
const chapterOptions = computed(() =>
  chapters.value.map((c) => ({ label: `${c.idx}. ${c.title || '第' + c.idx + '章'}`, value: c.idx })),
)

// ---- 剧情概括 ----
const sumStartIdx = ref(1)
const sumEndIdx = ref(1)
const streaming = ref(false)
const progressMsg = ref('')
const summaryResult = ref<SummaryResult | null>(null)
const summaryUsage = ref<UsageInfo | null>(null)
const renderedSummary = computed(() =>
  summaryResult.value ? md.render(summaryResult.value.summary || '') : '',
)

// ---- 人物分析 ----
const characters = ref<Character[]>([])
const extracting = ref(false)
const extractMsg = ref('')
const extractUsage = ref<UsageInfo | null>(null)
const newCharName = ref('')
const newCharAliases = ref('')
const selectedCharId = ref('')
const charStartIdx = ref(1)
const charEndIdx = ref(1)
const analyzing = ref(false)
const analyzingMsg = ref('')
const analysisResult = ref<CharacterAnalysis | null>(null)
const analyzeUsage = ref<UsageInfo | null>(null)
const analysisHistory = ref<CharacterAnalysisHistoryItem[]>([])

// 人物编辑
const charEditVisible = ref(false)
const charEditForm = reactive({ name: '', aliases: '', description: '' })
const charEditSaving = ref(false)

onMounted(async () => {
  const { data } = await http.get<Chapter[]>(`/books/${bookId.value}/chapters`)
  chapters.value = data
  if (data.length) {
    sumStartIdx.value = data[0].idx
    sumEndIdx.value = data[0].idx
    charStartIdx.value = data[0].idx
    charEndIdx.value = data[0].idx
    anchorChapterId.value = data[0].id
  }
  await loadCharacters()
  await loadBranches()
})

async function loadCharacters() {
  const { data } = await http.get<Character[]>(`/books/${bookId.value}/characters`)
  characters.value = data
}

async function loadAnalysisHistory() {
  if (!selectedCharId.value) {
    analysisHistory.value = []
    return
  }
  try {
    const { data } = await http.get<CharacterAnalysisHistoryItem[]>(
      `/characters/${selectedCharId.value}/analyses`,
    )
    analysisHistory.value = data
  } catch {
    analysisHistory.value = []
  }
}

function viewAnalysis(item: CharacterAnalysisHistoryItem) {
  analysisResult.value = item.analysis
  analyzeUsage.value = null
}

watch(selectedCharId, () => {
  loadAnalysisHistory()
})

function openCharEdit() {
  const c = characters.value.find((x) => x.id === selectedCharId.value)
  if (!c) {
    ElMessage.warning('请先选择人物')
    return
  }
  charEditForm.name = c.name
  charEditForm.aliases = c.aliases.join('，')
  charEditForm.description = c.description ?? ''
  charEditVisible.value = true
}

async function saveCharEdit() {
  if (!selectedCharId.value) return
  if (!charEditForm.name.trim()) {
    ElMessage.warning('人物名不能为空')
    return
  }
  charEditSaving.value = true
  try {
    const { data } = await http.put<Character>(`/characters/${selectedCharId.value}`, {
      name: charEditForm.name.trim(),
      aliases: charEditForm.aliases
        .split(/[,，]/)
        .map((s) => s.trim())
        .filter(Boolean),
      description: charEditForm.description || null,
    })
    const i = characters.value.findIndex((c) => c.id === data.id)
    if (i >= 0) characters.value[i] = data
    charEditVisible.value = false
    ElMessage.success('已保存')
  } finally {
    charEditSaving.value = false
  }
}

async function summarize() {
  streaming.value = true
  progressMsg.value = ''
  summaryResult.value = null
  summaryUsage.value = null
  try {
    await streamSSE(
      `/books/${bookId.value}/summaries`,
      { start_idx: sumStartIdx.value, end_idx: sumEndIdx.value },
      {
        onEvent: (e) => {
          if (e.event === 'progress') {
            const d = e.data as { message?: string }
            progressMsg.value = d?.message ?? ''
          }
          if (e.event === 'result') summaryResult.value = e.data as SummaryResult
          if (e.event === 'usage') summaryUsage.value = e.data as UsageInfo
        },
      },
    )
  } finally {
    streaming.value = false
  }
}

// ---- 已缓存摘要 ----
const cacheDialog = ref(false)
const cachedSummaries = ref<CachedSummaries | null>(null)
const loadingCached = ref(false)

async function openCachedSummaries() {
  loadingCached.value = true
  try {
    const { data } = await http.get<CachedSummaries>(`/books/${bookId.value}/summaries`)
    cachedSummaries.value = data
    cacheDialog.value = true
  } finally {
    loadingCached.value = false
  }
}

function useCachedSummary(sum: SummaryResult) {
  summaryResult.value = sum
  summaryUsage.value = null
  cacheDialog.value = false
}

async function extract() {
  extracting.value = true
  extractMsg.value = '开始抽取人物...'
  extractUsage.value = null
  try {
    await streamSSE(
      `/books/${bookId.value}/characters/extract`,
      { start_idx: null, end_idx: null },
      {
        onEvent: (e) => {
          if (e.event === 'start' || e.event === 'progress') {
            const d = e.data as { message?: string }
            extractMsg.value = d?.message ?? extractMsg.value
          }
          if (e.event === 'usage') extractUsage.value = e.data as UsageInfo
        },
      },
    )
    await loadCharacters()
    ElMessage.success('人物抽取完成')
  } finally {
    extracting.value = false
  }
}

async function addCharacter() {
  if (!newCharName.value.trim()) return
  await http.post(`/books/${bookId.value}/characters`, {
    name: newCharName.value.trim(),
    aliases: newCharAliases.value
      .split(/[,，]/)
      .map((s) => s.trim())
      .filter(Boolean),
  })
  newCharName.value = ''
  newCharAliases.value = ''
  await loadCharacters()
}

async function removeCharacter(id: string) {
  await http.delete(`/characters/${id}`)
  if (selectedCharId.value === id) selectedCharId.value = ''
  await loadCharacters()
}

async function analyze() {
  if (!selectedCharId.value) {
    ElMessage.warning('请先在下方人物标签里点选一个人物')
    return
  }
  analyzing.value = true
  analyzingMsg.value = '正在分析人物性格，约需 30~60 秒，请稍候...'
  analysisResult.value = null
  analyzeUsage.value = null
  try {
    await streamSSE(
      `/books/${bookId.value}/characters/analyze`,
      {
        character_id: selectedCharId.value,
        start_idx: charStartIdx.value,
        end_idx: charEndIdx.value,
      },
      {
        onEvent: (e) => {
          if (e.event === 'result') analysisResult.value = e.data as CharacterAnalysis
          if (e.event === 'error') ElMessage.error(String(e.data))
          if (e.event === 'usage') analyzeUsage.value = e.data as UsageInfo
        },
      },
    )
    await loadAnalysisHistory()
  } finally {
    analyzing.value = false
    analyzingMsg.value = ''
  }
}

// ---- IF 分支续写 ----
const anchorType = ref<'chapter' | 'plot'>('chapter')
const anchorChapterId = ref('')
const anchorPlotDesc = ref('')
const premise = ref('')
const targetWords = ref(10000)
const contextChapters = ref(20)
const constraint = ref<'reference' | 'strict'>('reference')
const writing = ref(false)
const writingMsg = ref('')
const writeText = ref('')
const writeUsage = ref<UsageInfo | null>(null)
const branches = ref<Branch[]>([])

async function loadBranches() {
  const { data } = await http.get<Branch[]>(`/books/${bookId.value}/branches`)
  branches.value = data
}

async function writeBranch() {
  if (!premise.value.trim()) {
    ElMessage.warning('请输入你想要的剧情')
    return
  }
  if (anchorType.value === 'chapter' && !anchorChapterId.value) {
    ElMessage.warning('请选择锚点章节')
    return
  }
  if (anchorType.value === 'plot' && !anchorPlotDesc.value.trim()) {
    ElMessage.warning('请输入锚点剧情描述')
    return
  }
  writing.value = true
  writingMsg.value = '正在续写...'
  writeText.value = ''
  writeUsage.value = null
  try {
    await streamSSE(
      `/books/${bookId.value}/branches`,
      {
        anchor_type: anchorType.value,
        anchor_chapter_id: anchorType.value === 'chapter' ? anchorChapterId.value : null,
        anchor_plot_desc: anchorType.value === 'plot' ? anchorPlotDesc.value : null,
        premise: premise.value,
        settings: {
          context_chapters: contextChapters.value,
          constraint: constraint.value,
          target_words: targetWords.value,
        },
      },
      {
        onEvent: (e) => {
          if (e.event === 'chat' && typeof e.data === 'string') writeText.value += e.data
          if (e.event === 'progress') {
            writingMsg.value = (e.data as { message?: string })?.message ?? writingMsg.value
          }
          if (e.event === 'result') {
            const d = e.data as { word_count?: number }
            writingMsg.value = `完成，共 ${d?.word_count ?? 0} 字`
          }
          if (e.event === 'error') ElMessage.error(String(e.data))
          if (e.event === 'usage') writeUsage.value = e.data as UsageInfo
        },
      },
    )
    await loadBranches()
  } finally {
    writing.value = false
  }
}

// ---- 继续续写（子分支） ----
const continueDialog = ref(false)
const continueTarget = ref<Branch | null>(null)
const continuePremise = ref('')
const continueWords = ref(10000)
const continueContextChapters = ref(20)
const continueConstraint = ref<'reference' | 'strict'>('reference')
const continueWriting = ref(false)
const continueMsg = ref('')
const continueText = ref('')
const continueUsage = ref<UsageInfo | null>(null)

function openContinue(node: Branch) {
  continueTarget.value = node
  continuePremise.value = ''
  continueWords.value = 10000
  continueContextChapters.value = 20
  continueConstraint.value = 'reference'
  continueText.value = ''
  continueMsg.value = ''
  continueUsage.value = null
  continueDialog.value = true
}

async function submitContinue() {
  const target = continueTarget.value
  if (!target) return
  if (!continuePremise.value.trim()) {
    ElMessage.warning('请输入你想要的剧情')
    return
  }
  continueWriting.value = true
  continueMsg.value = '正在续写...'
  continueText.value = ''
  continueUsage.value = null
  try {
    await streamSSE(
      `/branches/${target.id}/continue`,
      {
        premise: continuePremise.value,
        settings: {
          context_chapters: continueContextChapters.value,
          constraint: continueConstraint.value,
          target_words: continueWords.value,
        },
      },
      {
        onEvent: (e) => {
          if (e.event === 'chat' && typeof e.data === 'string') continueText.value += e.data
          if (e.event === 'progress') {
            continueMsg.value = (e.data as { message?: string })?.message ?? continueMsg.value
          }
          if (e.event === 'result') {
            const d = e.data as { word_count?: number }
            continueMsg.value = `完成，共 ${d?.word_count ?? 0} 字`
          }
          if (e.event === 'error') ElMessage.error(String(e.data))
          if (e.event === 'usage') continueUsage.value = e.data as UsageInfo
        },
      },
    )
    await loadBranches()
  } finally {
    continueWriting.value = false
  }
}
</script>

<template>
  <div>
    <h2>AI 助手</h2>

    <el-tabs v-model="activeTab">
      <!-- ============ 剧情概括 ============ -->
      <el-tab-pane label="剧情概括" name="summary">
        <el-card>
          <el-form :inline="true">
            <el-form-item label="起始章">
              <el-select v-model="sumStartIdx" style="width: 170px">
                <el-option v-for="o in chapterOptions" :key="o.value" :label="o.label" :value="o.value" />
              </el-select>
            </el-form-item>
            <el-form-item label="结束章">
              <el-select v-model="sumEndIdx" style="width: 170px">
                <el-option v-for="o in chapterOptions" :key="o.value" :label="o.label" :value="o.value" />
              </el-select>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="streaming" @click="summarize">生成概括</el-button>
              <el-button :loading="loadingCached" @click="openCachedSummaries">已缓存摘要</el-button>
            </el-form-item>
          </el-form>
        </el-card>

        <el-card v-if="streaming || summaryResult" class="result-card">
          <template v-if="summaryResult">
            <div class="markdown-body" v-html="renderedSummary" />
            <el-divider />
            <div v-if="summaryResult.key_turning_points?.length">
              <h4>关键转折</h4>
              <ul><li v-for="(t, i) in summaryResult.key_turning_points" :key="i">{{ t }}</li></ul>
            </div>
            <div v-if="summaryResult.foreshadowing?.length">
              <h4>伏笔与线索</h4>
              <ul><li v-for="(f, i) in summaryResult.foreshadowing" :key="i">{{ f }}</li></ul>
            </div>
            <div v-if="summaryResult.characters_involved?.length">
              <h4>涉及人物</h4>
              <el-tag v-for="(c, i) in summaryResult.characters_involved" :key="i" class="char-tag">{{ c }}</el-tag>
            </div>
            <div v-if="summaryResult.next_hint">
              <h4>章末钩子</h4>
              <p>{{ summaryResult.next_hint }}</p>
            </div>
            <div v-if="summaryUsage" class="usage-line">{{ usageText(summaryUsage) }}</div>
          </template>
          <template v-else>
            <div class="streaming-status">
              <el-progress :indeterminate="true" :duration="2" />
              <p>{{ progressMsg || '正在生成概括...' }}</p>
            </div>
          </template>
        </el-card>
        <el-dialog v-model="cacheDialog" title="已缓存摘要" width="680px">
          <template v-if="cachedSummaries">
            <h4>章节摘要（{{ cachedSummaries.chapter_summaries.length }}）</h4>
            <div v-if="!cachedSummaries.chapter_summaries.length" class="extract-msg">暂无</div>
            <div
              v-for="item in cachedSummaries.chapter_summaries"
              :key="item.chapter_id"
              class="history-item"
            >
              <span class="history-range">第 {{ item.chapter_idx }} 章</span>
              <span class="history-time">{{ item.model }}</span>
              <el-button size="small" text @click="useCachedSummary(item.summary)">查看</el-button>
            </div>
            <h4>区间摘要（{{ cachedSummaries.range_summaries.length }}）</h4>
            <div v-if="!cachedSummaries.range_summaries.length" class="extract-msg">暂无</div>
            <div
              v-for="item in cachedSummaries.range_summaries"
              :key="item.id"
              class="history-item"
            >
              <span class="history-range">第 {{ item.start_idx }}~{{ item.end_idx }} 章</span>
              <span class="history-time">{{ item.model }}</span>
              <el-button size="small" text @click="useCachedSummary(item.summary)">查看</el-button>
            </div>
          </template>
        </el-dialog>
      </el-tab-pane>

      <!-- ============ 人物分析 ============ -->
      <el-tab-pane label="人物分析" name="character">
        <el-card>
          <div class="char-toolbar">
            <el-button type="primary" :loading="extracting" @click="extract">自动抽取人物</el-button>
            <span v-if="extractMsg" class="extract-msg">{{ extractMsg }}</span>
            <span v-if="extractUsage" class="extract-msg">{{ usageText(extractUsage) }}</span>
          </div>
          <el-divider />
          <div class="char-add">
            <el-input v-model="newCharName" placeholder="人物名" style="width: 160px" />
            <el-input v-model="newCharAliases" placeholder="别名（逗号分隔）" style="width: 220px" />
            <el-button @click="addCharacter">手动新增</el-button>
          </div>
          <div v-if="characters.length" class="char-list">
            <div class="char-list-hint">点击下方人物标签，选中要分析的人物</div>
            <el-tag
              v-for="c in characters"
              :key="c.id"
              class="char-item"
              :type="selectedCharId === c.id ? 'primary' : 'info'"
              closable
              @click="selectedCharId = c.id"
              @close="removeCharacter(c.id)"
            >
              {{ c.name }}
            </el-tag>
          </div>
          <el-empty v-else description="暂无人物，先自动抽取或手动新增" :image-size="60" />
        </el-card>

        <el-card class="result-card">
          <el-form :inline="true">
            <el-form-item label="人物">
              <el-select v-model="selectedCharId" style="width: 160px" placeholder="选择人物">
                <el-option v-for="c in characters" :key="c.id" :label="c.name" :value="c.id" />
              </el-select>
              <el-button :disabled="!selectedCharId" style="margin-left: 8px" @click="openCharEdit">
                编辑
              </el-button>
            </el-form-item>
            <el-form-item label="范围">
              <el-select v-model="charStartIdx" style="width: 130px">
                <el-option v-for="o in chapterOptions" :key="o.value" :label="o.label" :value="o.value" />
              </el-select>
              <span style="margin: 0 4px">~</span>
              <el-select v-model="charEndIdx" style="width: 130px">
                <el-option v-for="o in chapterOptions" :key="o.value" :label="o.label" :value="o.value" />
              </el-select>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="analyzing" :disabled="!selectedCharId" @click="analyze">分析性格</el-button>
              <span v-if="analyzing" class="extract-msg">{{ analyzingMsg }}</span>
              <span v-else-if="!selectedCharId" class="extract-msg">请先在上方点选人物</span>
            </el-form-item>
          </el-form>

          <template v-if="analysisResult">
            <el-alert
              :title="analysisResult.verdict === 'transformation' ? '性格转变' : '人物丰满'"
              :type="analysisResult.verdict === 'transformation' ? 'warning' : 'success'"
              :closable="false"
              show-icon
            />
            <div class="profile-section">
              <h4>性格标签</h4>
              <el-tag v-for="t in analysisResult.profile.personality_traits" :key="t" class="char-tag">{{ t }}</el-tag>
              <h4>信念 / 价值观</h4>
              <ul><li v-for="(b, i) in analysisResult.profile.beliefs" :key="i">{{ b }}</li></ul>
              <h4>行为模式</h4>
              <ul><li v-for="(b, i) in analysisResult.profile.behavior_patterns" :key="i">{{ b }}</li></ul>
              <h4>目标 / 动机</h4>
              <ul><li v-for="(g, i) in analysisResult.profile.goals" :key="i">{{ g }}</li></ul>
            </div>

            <template v-if="analysisResult.changes.length">
              <el-divider content-position="left">性格变化</el-divider>
              <el-table :data="analysisResult.changes" border size="small">
                <el-table-column prop="dimension" label="维度" width="100" />
                <el-table-column prop="before" label="之前" width="140" />
                <el-table-column prop="after" label="之后" width="140" />
                <el-table-column prop="reason" label="原因" min-width="200" />
                <el-table-column label="类型" width="110">
                  <template #default="{ row }">
                    <el-tag :type="row.change_type === 'transformation' ? 'warning' : 'success'" size="small">
                      {{ row.change_type === 'transformation' ? '转变' : '丰满' }}
                    </el-tag>
                  </template>
                </el-table-column>
              </el-table>
            </template>

            <template v-if="analysisResult.chapter_profiles?.length">
              <el-divider content-position="left">
                分章性格档案（{{ analysisResult.chapter_profiles.length }} 章）
              </el-divider>
              <el-collapse>
                <el-collapse-item
                  v-for="p in analysisResult.chapter_profiles"
                  :key="p.chapter"
                  :title="`第 ${p.chapter} 章`"
                >
                  <div v-if="p.personality_traits.length">
                    <b>性格标签：</b>{{ p.personality_traits.join('、') }}
                  </div>
                  <div v-if="p.beliefs.length"><b>信念：</b>{{ p.beliefs.join('；') }}</div>
                  <div v-if="p.behavior_patterns.length">
                    <b>行为模式：</b>{{ p.behavior_patterns.join('；') }}
                  </div>
                  <div v-if="p.goals.length"><b>目标：</b>{{ p.goals.join('；') }}</div>
                </el-collapse-item>
              </el-collapse>
            </template>

            <el-divider content-position="left">原文证据</el-divider>
            <div v-for="(ev, i) in analysisResult.evidence" :key="i" class="evidence-item">
              <span class="ev-chapter">第{{ ev.chapter }}章</span>
              <el-tag size="small">{{ ev.trait }}</el-tag>
              <p class="ev-quote">「{{ ev.quote }}」</p>
            </div>

            <el-divider content-position="left">结论</el-divider>
            <p>{{ analysisResult.summary }}</p>
            <div v-if="analyzeUsage" class="usage-line">{{ usageText(analyzeUsage) }}</div>
          </template>

          <template v-if="analysisHistory.length">
            <el-divider content-position="left">历史分析（{{ analysisHistory.length }}）</el-divider>
            <div v-for="h in analysisHistory" :key="h.id" class="history-item">
              <span class="history-range">第 {{ h.range_a_start }}~{{ h.range_a_end }} 章</span>
              <el-tag size="small" :type="h.verdict === 'transformation' ? 'warning' : 'success'">
                {{ h.verdict === 'transformation' ? '性格转变' : '人物丰满' }}
              </el-tag>
              <span class="history-time">{{ h.created_at.slice(0, 19).replace('T', ' ') }}</span>
              <el-button size="small" text @click="viewAnalysis(h)">查看</el-button>
            </div>
          </template>
        </el-card>

        <el-dialog v-model="charEditVisible" title="编辑人物" width="520px">
          <el-form label-width="70px">
            <el-form-item label="姓名">
              <el-input v-model="charEditForm.name" />
            </el-form-item>
            <el-form-item label="别名">
              <el-input v-model="charEditForm.aliases" placeholder="逗号分隔" />
            </el-form-item>
            <el-form-item label="描述">
              <el-input v-model="charEditForm.description" type="textarea" :rows="3" />
            </el-form-item>
          </el-form>
          <template #footer>
            <el-button @click="charEditVisible = false">取消</el-button>
            <el-button type="primary" :loading="charEditSaving" @click="saveCharEdit">保存</el-button>
          </template>
        </el-dialog>
      </el-tab-pane>

      <!-- ============ IF 分支续写 ============ -->
      <el-tab-pane label="IF 分支续写" name="branch">
        <el-card>
          <el-form label-width="90px">
            <el-form-item label="锚点类型">
              <el-radio-group v-model="anchorType">
                <el-radio value="chapter">按章节</el-radio>
                <el-radio value="plot">按剧情描述</el-radio>
              </el-radio-group>
            </el-form-item>
            <el-form-item v-if="anchorType === 'chapter'" label="锚点章节">
              <el-select v-model="anchorChapterId" style="width: 280px" placeholder="选择章节">
                <el-option
                  v-for="ch in chapters"
                  :key="ch.id"
                  :label="`${ch.idx}. ${ch.title || '第' + ch.idx + '章'}`"
                  :value="ch.id"
                />
              </el-select>
            </el-form-item>
            <el-form-item v-if="anchorType === 'plot'" label="锚点剧情">
              <el-input v-model="anchorPlotDesc" placeholder="描述剧情，如：段誉在无量山误入琅嬛福地" style="width: 420px" />
            </el-form-item>
            <el-form-item label="想要剧情">
              <el-input
                v-model="premise"
                type="textarea"
                :rows="3"
                placeholder="描述你想要的剧情走向，如：段誉没有去天龙寺，而是独自踏上寻亲之路"
                style="width: 500px"
              />
            </el-form-item>
            <el-form-item label="目标字数">
              <el-input-number v-model="targetWords" :min="500" :max="50000" :step="500" />
            </el-form-item>
            <el-form-item label="前情章数">
              <el-input-number v-model="contextChapters" :min="1" :max="100" :step="1" />
              <span class="extract-msg" style="margin-left: 8px">读取前 N 章摘要作为前情</span>
            </el-form-item>
            <el-form-item label="约束强度">
              <el-radio-group v-model="constraint">
                <el-radio value="reference">仅参考（推荐）</el-radio>
                <el-radio value="strict">严格遵循</el-radio>
              </el-radio-group>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="writing" @click="writeBranch">开始续写</el-button>
              <span v-if="writing" class="extract-msg">{{ writingMsg }}</span>
            </el-form-item>
          </el-form>
        </el-card>

        <el-card v-if="writeText" class="result-card">
          <h3>续写结果</h3>
          <div class="write-body">{{ writeText }}</div>
          <div v-if="writeUsage" class="usage-line">{{ usageText(writeUsage) }}</div>
        </el-card>

        <el-card v-if="branches.length" class="result-card">
          <h3>已有分支（{{ branches.length }} 个根分支）</h3>
          <BranchTreeNode
            v-for="b in branches"
            :key="b.id"
            :node="b"
            :depth="0"
            @continue="openContinue"
          />
        </el-card>

        <el-dialog v-model="continueDialog" title="继续续写" width="640px">
          <div v-if="continueTarget" class="continue-target">
            <span class="continue-label">基于分支：</span>
            {{ continueTarget.title || continueTarget.premise }}
          </div>
          <el-form label-width="80px">
            <el-form-item label="想要剧情">
              <el-input
                v-model="continuePremise"
                type="textarea"
                :rows="3"
                placeholder="描述接下来想要的剧情走向"
              />
            </el-form-item>
            <el-form-item label="目标字数">
              <el-input-number v-model="continueWords" :min="500" :max="50000" :step="500" />
            </el-form-item>
            <el-form-item label="前情章数">
              <el-input-number v-model="continueContextChapters" :min="1" :max="100" :step="1" />
            </el-form-item>
            <el-form-item label="约束强度">
              <el-radio-group v-model="continueConstraint">
                <el-radio value="reference">仅参考</el-radio>
                <el-radio value="strict">严格遵循</el-radio>
              </el-radio-group>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="continueWriting" @click="submitContinue">开始续写</el-button>
              <span v-if="continueMsg" class="extract-msg">{{ continueMsg }}</span>
            </el-form-item>
          </el-form>
          <div v-if="continueText" class="write-body continue-result">{{ continueText }}</div>
          <div v-if="continueUsage" class="usage-line">{{ usageText(continueUsage) }}</div>
        </el-dialog>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<style scoped>
.result-card {
  margin-top: 16px;
}
.markdown-body {
  line-height: 1.8;
}
.char-tag {
  margin: 0 8px 8px 0;
}
.char-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
}
.extract-msg {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
.char-add {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}
.char-list {
  margin-top: 8px;
}
.char-list-hint {
  color: var(--el-text-color-secondary);
  font-size: 13px;
  margin-bottom: 8px;
}
.char-item {
  cursor: pointer;
  margin: 0 8px 8px 0;
}
.profile-section h4 {
  margin: 12px 0 6px;
}
.evidence-item {
  margin-bottom: 10px;
}
.ev-chapter {
  font-weight: 600;
  margin-right: 8px;
}
.ev-quote {
  margin: 4px 0 0;
  color: var(--el-text-color-regular);
  font-size: 13px;
}
.streaming-status {
  color: var(--el-text-color-secondary);
}
.history-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 0;
  font-size: 13px;
}
.history-range {
  min-width: 110px;
}
.history-time {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.usage-line {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  margin-top: 8px;
}
.write-body {
  white-space: pre-wrap;
  line-height: 2;
  max-height: 480px;
  overflow: auto;
}
.continue-target {
  margin-bottom: 12px;
  color: var(--el-text-color-regular);
  font-size: 13px;
}
.continue-label {
  color: var(--el-text-color-secondary);
}
.continue-result {
  max-height: 320px;
  margin-top: 8px;
  padding: 8px 10px;
  border-radius: 4px;
  background: var(--el-fill-color-light);
  font-size: 14px;
}
.branch-item {
  padding: 8px 0;
  border-bottom: 1px solid var(--el-border-color-lighter);
}
.branch-title {
  font-weight: 600;
}
.branch-meta {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
</style>
