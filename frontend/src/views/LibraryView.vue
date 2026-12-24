<script setup lang="ts">
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { UploadFilled } from '@element-plus/icons-vue'
import { useBooksStore } from '@/stores/books'
import { http } from '@/api/client'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { Book, Task } from '@/types'

const router = useRouter()
const store = useBooksStore()
const uploading = ref(false)
const progress = ref(0)
const taskId = ref('')
let pollTimer: number | undefined

const editVisible = ref(false)
const editBook = ref<Book | null>(null)
const editForm = reactive({ title: '', author: '', description: '', cover: '' })
const savingEdit = ref(false)

onMounted(() => {
  store.fetchBooks()
})

async function handleUpload(options: { file: File }) {
  uploading.value = true
  progress.value = 0
  try {
    taskId.value = await store.importBook(options.file)
    pollTimer = window.setInterval(pollTask, 1000)
  } catch {
    uploading.value = false
  }
}

async function pollTask() {
  if (!taskId.value) return
  try {
    const { data } = await http.get<Task>(`/tasks/${taskId.value}`)
    progress.value = Math.round(data.progress * 100)
    if (data.status === 'done') {
      stopPolling()
      ElMessage.success('导入完成')
      store.fetchBooks()
    } else if (data.status === 'failed') {
      stopPolling()
      ElMessage.error(data.error ?? '导入失败')
    }
  } catch {
    stopPolling()
  }
}

function stopPolling() {
  uploading.value = false
  if (pollTimer) window.clearInterval(pollTimer)
}

function openBook(id: string) {
  router.push(`/book/${id}`)
}

function openEdit(book: Book) {
  editBook.value = book
  editForm.title = book.title
  editForm.author = book.author ?? ''
  editForm.description = book.description ?? ''
  editForm.cover = book.cover ?? ''
  editVisible.value = true
}

async function saveEdit() {
  if (!editBook.value) return
  if (!editForm.title.trim()) {
    ElMessage.warning('书名不能为空')
    return
  }
  savingEdit.value = true
  try {
    const { data } = await http.put<Book>(`/books/${editBook.value.id}`, {
      title: editForm.title,
      author: editForm.author || null,
      description: editForm.description || null,
      cover: editForm.cover || null,
    })
    const i = store.books.findIndex((b) => b.id === data.id)
    if (i >= 0) store.books[i] = data
    editVisible.value = false
    ElMessage.success('已保存')
  } finally {
    savingEdit.value = false
  }
}

async function deleteBook(book: Book) {
  try {
    await ElMessageBox.confirm(
      `确定删除《${book.title}》吗？该书的章节、摘要、人物分析和分支都会一并删除。`,
      '删除确认',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  await store.removeBook(book.id)
  ElMessage.success('已删除')
}
</script>

<template>
  <div>
    <div class="toolbar">
      <h2>书库</h2>
      <el-upload
        :show-file-list="false"
        accept=".txt,.epub"
        :http-request="handleUpload"
        :disabled="uploading"
      >
        <el-button type="primary" :icon="UploadFilled" :loading="uploading">
          {{ uploading ? `导入中 ${progress}%` : '导入小说' }}
        </el-button>
      </el-upload>
    </div>

    <el-empty v-if="!store.loading && store.books.length === 0" description="暂无小说，点击右上角导入" />

    <el-row :gutter="16">
      <el-col v-for="book in store.books" :key="book.id" :span="6">
        <el-card class="book-card" shadow="hover" @click="openBook(book.id)">
          <div class="book-title">{{ book.title }}</div>
          <div class="book-meta">{{ book.author ?? '未知作者' }}</div>
          <div class="book-meta">{{ book.chapter_count }} 章</div>
          <div v-if="book.description" class="book-desc">{{ book.description }}</div>
          <div class="book-actions">
            <el-button size="small" text @click.stop="openEdit(book)">编辑</el-button>
            <el-button size="small" text type="danger" @click.stop="deleteBook(book)">删除</el-button>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-dialog v-model="editVisible" title="编辑书籍信息" width="560px">
      <el-form label-width="70px">
        <el-form-item label="书名">
          <el-input v-model="editForm.title" />
        </el-form-item>
        <el-form-item label="作者">
          <el-input v-model="editForm.author" />
        </el-form-item>
        <el-form-item label="简介">
          <el-input v-model="editForm.description" type="textarea" :rows="4" />
        </el-form-item>
        <el-form-item label="封面 URL">
          <el-input v-model="editForm.cover" placeholder="https://..." />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingEdit" @click="saveEdit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}
.book-card {
  cursor: pointer;
  margin-bottom: 16px;
}
.book-title {
  font-size: 16px;
  font-weight: 600;
  margin-bottom: 8px;
}
.book-meta {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
.book-desc {
  color: var(--el-text-color-regular);
  font-size: 12px;
  margin-top: 6px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.book-actions {
  margin-top: 8px;
  display: flex;
  justify-content: flex-end;
  gap: 4px;
}
</style>
