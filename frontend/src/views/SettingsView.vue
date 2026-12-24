<script setup lang="ts">
import { onMounted } from 'vue'
import { useModelStore } from '@/stores/model'
import { ElMessage } from 'element-plus'
import { http } from '@/api/client'
import type { ModelProvider, UsageSummary } from '@/types'

const store = useModelStore()
const usage = ref<UsageSummary | null>(null)

const KIND_LABELS: Record<string, string> = {
  summary: '剧情概括',
  character_extract: '人物抽取',
  character_analyze: '人物分析',
  branch_write: 'IF 续写',
}

const form = reactive({
  provider: 'deepseek' as ModelProvider,
  api_key: '',
  base_url: '',
  model_name: '',
})

onMounted(async () => {
  await store.fetchConfig()
  if (store.config) {
    form.provider = store.config.provider
    form.base_url = store.config.base_url ?? ''
    form.model_name = store.config.model_name
  }
  await loadUsage()
})

async function loadUsage() {
  const { data } = await http.get<UsageSummary>('/usage/summary')
  usage.value = data
}

async function save() {
  await store.saveConfig(form)
  ElMessage.success('已保存')
}

async function test() {
  const res = await store.testConnection(form.provider)
  if (res.ok) ElMessage.success(res.message)
  else ElMessage.error(res.message)
}
</script>

<template>
  <div>
    <h2>模型设置</h2>
    <el-card class="settings-card">
      <el-form label-width="120px">
        <el-form-item label="调用方式">
          <el-radio-group v-model="form.provider">
            <el-radio value="deepseek">DeepSeek API</el-radio>
            <el-radio value="ollama">Ollama（本地）</el-radio>
          </el-radio-group>
        </el-form-item>

        <el-form-item v-if="form.provider === 'deepseek'" label="API Key">
          <el-input v-model="form.api_key" type="password" show-password placeholder="sk-..." />
        </el-form-item>

        <el-form-item v-if="form.provider === 'deepseek'" label="Base URL">
          <el-input v-model="form.base_url" placeholder="https://api.deepseek.com" />
        </el-form-item>

        <el-form-item v-if="form.provider === 'ollama'" label="服务地址">
          <el-input v-model="form.base_url" placeholder="http://192.168.x.x:11434" />
        </el-form-item>

        <el-form-item label="模型名">
          <el-input
            v-model="form.model_name"
            :placeholder="form.provider === 'deepseek' ? 'deepseek-flash' : 'qwen2.5:7b'"
          />
        </el-form-item>

        <el-form-item>
          <el-button type="primary" @click="save">保存</el-button>
          <el-button @click="test">测试连接</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="settings-card usage-card">
      <template #header>
        <span>累计 Token 用量</span>
      </template>
      <template v-if="usage">
        <div class="usage-total">
          输入 {{ usage.total.prompt_tokens }} · 输出 {{ usage.total.completion_tokens }} · 合计
          <b>{{ usage.total.total_tokens }}</b> tokens
          <span class="usage-count">（共 {{ usage.count }} 次操作）</span>
        </div>
        <div v-for="k in usage.by_kind" :key="k.kind" class="usage-kind">
          {{ KIND_LABELS[k.kind] ?? k.kind }}：{{ k.total_tokens }} tokens
        </div>
      </template>
      <div v-else class="usage-total">暂无用量记录</div>
    </el-card>
  </div>
</template>

<style scoped>
.settings-card {
  max-width: 560px;
}
.usage-card {
  margin-top: 16px;
}
.usage-total {
  font-size: 14px;
}
.usage-count {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.usage-kind {
  margin-top: 4px;
  font-size: 13px;
  color: var(--el-text-color-regular);
}
</style>
