<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Branch } from '@/types'

defineOptions({ name: 'BranchTreeNode' })

const props = defineProps<{
  node: Branch
  depth?: number
}>()

const emit = defineEmits<{
  (e: 'continue', node: Branch): void
}>()

const showContent = ref(false)

const totalWords = computed(() =>
  props.node.contents.reduce((s, c) => s + c.word_count, 0),
)
</script>

<template>
  <div class="branch-node">
    <div class="branch-line">
      <div class="branch-main">
        <span class="branch-title">{{ node.title || node.premise || '未命名分支' }}</span>
        <span class="branch-meta">{{ totalWords }} 字</span>
      </div>
      <div class="branch-actions">
        <el-button size="small" text @click="showContent = !showContent">
          {{ showContent ? '收起正文' : '查看正文' }}
        </el-button>
        <el-button size="small" type="primary" link @click="emit('continue', node)">
          继续续写
        </el-button>
      </div>
    </div>
    <div v-if="node.premise" class="branch-premise">{{ node.premise }}</div>
    <div v-if="showContent" class="branch-content">
      <div v-for="c in node.contents" :key="c.id" class="write-body">{{ c.content }}</div>
    </div>
    <div v-if="node.children?.length" class="branch-children">
      <BranchTreeNode
        v-for="child in node.children"
        :key="child.id"
        :node="child"
        :depth="(depth ?? 0) + 1"
        @continue="emit('continue', $event)"
      />
    </div>
  </div>
</template>

<style scoped>
.branch-node {
  margin-top: 10px;
  padding-left: 12px;
  border-left: 2px solid var(--el-border-color-light);
}
.branch-line {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}
.branch-main {
  min-width: 0;
}
.branch-title {
  font-weight: 600;
  word-break: break-all;
}
.branch-meta {
  margin-left: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.branch-premise {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  margin-top: 2px;
}
.branch-actions {
  display: flex;
  gap: 4px;
  flex-shrink: 0;
}
.branch-children {
  margin-top: 4px;
}
.branch-content {
  margin: 8px 0;
  padding: 8px 10px;
  border-radius: 4px;
  background: var(--el-fill-color-light);
}
.write-body {
  white-space: pre-wrap;
  line-height: 2;
  font-size: 14px;
}
</style>
