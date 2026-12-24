<script setup lang="ts">
import { nextTick, onMounted, reactive, watch } from 'vue'
import { useRoute } from 'vue-router'
import { http } from '@/api/client'
import { useBooksStore } from '@/stores/books'
import { ElMessage } from 'element-plus'
import type { Chapter } from '@/types'

const route = useRoute()
const bookId = computed(() => route.params.id as string)
const store = useBooksStore()

const chapters = ref<Chapter[]>([])
const current = ref<Chapter | null>(null)
const content = ref('')
const loadingContent = ref(false)
const editVisible = ref(false)
const editTitle = ref('')
const editContent = ref('')
const savingEdit = ref(false)

const needsFixCount = computed(() => chapters.value.filter((c) => c.needs_fix).length)

// ---- 阅读设置（字号 / 字体 / 主题）----
interface ReaderSettings {
  fontSize: number
  fontFamily: 'system' | 'serif' | 'kai'
  theme: 'light' | 'sepia' | 'dark'
}

const READER_SETTINGS_KEY = 'plotlens_reader_settings'

const settings = reactive<ReaderSettings>({
  fontSize: 16,
  fontFamily: 'system',
  theme: 'light',
})

const fontFamilyMap: Record<ReaderSettings['fontFamily'], string> = {
  system: '-apple-system, "PingFang SC", "Microsoft YaHei", sans-serif',
  serif: '"Songti SC", SimSun, serif',
  kai: '"Kaiti SC", KaiTi, STKaiti, serif',
}

function loadSettings() {
  try {
    const raw = localStorage.getItem(READER_SETTINGS_KEY)
    if (raw) Object.assign(settings, JSON.parse(raw))
  } catch {
    // ignore
  }
}

watch(
  settings,
  () => {
    localStorage.setItem(READER_SETTINGS_KEY, JSON.stringify(settings))
  },
  { deep: true },
)

// ---- 阅读进度记忆（上次章节 + 滚动位置）----
interface BookProgress {
  chapterId: string
  scrollTop: number
}

const contentMain = ref<any>(null)
let scrollTimer: number | undefined

function progressKey() {
  return `plotlens_progress_${bookId.value}`
}

function loadProgress(): BookProgress | null {
  try {
    const raw = localStorage.getItem(progressKey())
    return raw ? (JSON.parse(raw) as BookProgress) : null
  } catch {
    return null
  }
}

function saveProgress(chapterId: string, scrollTop: number) {
  try {
    localStorage.setItem(progressKey(), JSON.stringify({ chapterId, scrollTop }))
  } catch {
    // ignore
  }
}

function getContentEl(): HTMLElement | null {
  const c = contentMain.value
  if (!c) return null
  if (c instanceof HTMLElement) return c
  if (c.$el instanceof HTMLElement) return c.$el
  return document.querySelector('.reader .content') as HTMLElement | null
}

function setScrollTop(top: number) {
  const el = getContentEl()
  if (el) el.scrollTop = top
}

function handleContentScroll(e: Event) {
  const top = (e.target as HTMLElement).scrollTop
  if (scrollTimer) window.clearTimeout(scrollTimer)
  scrollTimer = window.setTimeout(() => {
    if (current.value) saveProgress(current.value.id, top)
  }, 300)
}

onMounted(async () => {
  loadSettings()
  store.setCurrentBookId(bookId.value)
  const { data } = await http.get<Chapter[]>(`/books/${bookId.value}/chapters`)
  chapters.value = data
  const saved = loadProgress()
  const target = data.find((c) => c.id === saved?.chapterId) ?? data[0]
  if (target) await selectChapter(target, target.id === saved?.chapterId)
})

async function selectChapter(ch: Chapter, restoreScroll = false) {
  current.value = ch
  loadingContent.value = true
  try {
    const { data } = await http.get<{ content: string }>(`/chapters/${ch.id}`)
    content.value = data.content
    let top = 0
    if (restoreScroll) {
      const saved = loadProgress()
      if (saved?.chapterId === ch.id) top = saved.scrollTop ?? 0
    }
    await nextTick()
    setScrollTop(top)
    saveProgress(ch.id, top)
  } finally {
    loadingContent.value = false
  }
}

function openEdit() {
  if (!current.value) return
  editTitle.value = current.value.title ?? ''
  editContent.value = content.value
  editVisible.value = true
}

async function saveEdit() {
  if (!current.value) return
  savingEdit.value = true
  try {
    const { data } = await http.put<Chapter>(`/chapters/${current.value.id}`, {
      title: editTitle.value,
      content: editContent.value,
      needs_fix: false,
    })
    const i = chapters.value.findIndex((c) => c.id === data.id)
    if (i >= 0) chapters.value[i] = data
    current.value = data
    content.value = editContent.value
    editVisible.value = false
    ElMessage.success('已保存')
  } finally {
    savingEdit.value = false
  }
}
</script>

<template>
  <el-container class="reader" :class="`theme-${settings.theme}`">
    <el-aside width="240px" class="toc">
      <div class="toc-title">
        目录
        <span v-if="needsFixCount" class="toc-warn">（{{ needsFixCount }} 章待修正）</span>
      </div>
      <el-scrollbar height="calc(100vh - 80px)">
        <div
          v-for="ch in chapters"
          :key="ch.id"
          class="toc-item"
          :class="{ active: current?.id === ch.id }"
          @click="selectChapter(ch)"
        >
          <span>{{ ch.idx }}. {{ ch.title || `第${ch.idx}章` }}</span>
          <el-tag v-if="ch.needs_fix" size="small" type="warning">待修正</el-tag>
        </div>
      </el-scrollbar>
    </el-aside>
    <el-main ref="contentMain" class="content" @scroll="handleContentScroll">
      <div class="reader-toolbar">
        <el-button type="primary" @click="$router.push(`/book/${bookId}/ai`)">AI 助手</el-button>
        <el-button :disabled="!current" @click="openEdit">编辑本章</el-button>
        <el-popover placement="bottom-end" :width="340" trigger="click">
          <template #reference>
            <el-button>阅读设置</el-button>
          </template>
          <div class="reader-settings">
            <div class="setting-row">
              <span class="setting-label">字号</span>
              <el-slider v-model="settings.fontSize" :min="12" :max="30" :step="1" class="setting-slider" />
              <span class="setting-value">{{ settings.fontSize }}px</span>
            </div>
            <div class="setting-row">
              <span class="setting-label">字体</span>
              <el-radio-group v-model="settings.fontFamily" size="small">
                <el-radio-button value="system">默认</el-radio-button>
                <el-radio-button value="serif">宋体</el-radio-button>
                <el-radio-button value="kai">楷体</el-radio-button>
              </el-radio-group>
            </div>
            <div class="setting-row">
              <span class="setting-label">主题</span>
              <el-radio-group v-model="settings.theme" size="small">
                <el-radio-button value="light">浅色</el-radio-button>
                <el-radio-button value="sepia">护眼</el-radio-button>
                <el-radio-button value="dark">暗色</el-radio-button>
              </el-radio-group>
            </div>
          </div>
        </el-popover>
      </div>
      <el-alert
        v-if="current?.needs_fix"
        class="needs-fix-alert"
        type="warning"
        :closable="false"
        show-icon
        title="该章节疑似识别异常（未识别到「第X章」），请检查章节标题或正文后手动修正"
      />
      <h1 v-if="current" class="chapter-title">{{ current.title || `第${current.idx}章` }}</h1>
      <div
        v-loading="loadingContent"
        class="chapter-content"
        :style="{ fontSize: settings.fontSize + 'px', fontFamily: fontFamilyMap[settings.fontFamily] }"
      >
        <p v-for="(p, i) in content.split('\n').filter(Boolean)" :key="i">{{ p }}</p>
      </div>
    </el-main>

    <el-dialog v-model="editVisible" title="编辑本章" width="720px">
      <el-form label-width="70px">
        <el-form-item label="标题">
          <el-input v-model="editTitle" />
        </el-form-item>
        <el-form-item label="正文">
          <el-input v-model="editContent" type="textarea" :rows="16" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingEdit" @click="saveEdit">
          保存并标记为已修正
        </el-button>
      </template>
    </el-dialog>
  </el-container>
</template>

<style scoped>
.reader {
  height: calc(100vh - 32px);
  --reader-bg: #ffffff;
  --reader-text: #303133;
  --reader-border: var(--el-border-color);
  background: var(--reader-bg);
  color: var(--reader-text);
  transition: background-color 0.2s, color 0.2s;
}
.reader.theme-sepia {
  --reader-bg: #f6ecd9;
  --reader-text: #5b4636;
  --reader-border: #d8c7a5;
}
.reader.theme-dark {
  --reader-bg: #1b1b1b;
  --reader-text: #c9c9c9;
  --reader-border: #3a3a3a;
}
.toc {
  border-right: 1px solid var(--reader-border);
  background: var(--reader-bg);
  color: var(--reader-text);
}
.content {
  background: var(--reader-bg);
  color: var(--reader-text);
}
.toc-title {
  padding: 12px;
  font-weight: 600;
}
.toc-warn {
  color: var(--el-color-warning);
  font-size: 12px;
  font-weight: normal;
}
.toc-item {
  padding: 8px 12px;
  cursor: pointer;
  font-size: 14px;
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.toc-item.active {
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
}
.reader.theme-dark .toc-item.active {
  background: rgba(64, 158, 255, 0.18);
}
.chapter-title {
  margin-top: 0;
  color: var(--reader-text);
}
.reader-toolbar {
  margin-bottom: 12px;
  display: flex;
  gap: 8px;
  align-items: center;
}
.needs-fix-alert {
  margin-bottom: 12px;
}
.chapter-content {
  line-height: 2;
  font-size: 16px;
  max-width: 720px;
}
.reader-settings {
  font-size: 13px;
}
.setting-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}
.setting-label {
  width: 32px;
  color: var(--el-text-color-secondary);
}
.setting-slider {
  flex: 1;
}
.setting-value {
  width: 40px;
  text-align: right;
}
</style>
