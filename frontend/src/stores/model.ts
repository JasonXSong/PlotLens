import { defineStore } from 'pinia'
import { http } from '@/api/client'
import type { ModelConfig, ModelProvider } from '@/types'

export const useModelStore = defineStore('model', {
  state: () => ({
    config: null as ModelConfig | null,
    loading: false,
  }),
  getters: {
    provider: (state) => state.config?.provider ?? 'deepseek',
  },
  actions: {
    async fetchConfig() {
      this.loading = true
      try {
        const { data } = await http.get<ModelConfig>('/models/config')
        this.config = data
      } finally {
        this.loading = false
      }
    },
    async saveConfig(payload: Partial<ModelConfig>) {
      const { data } = await http.put<ModelConfig>('/models/config', payload)
      this.config = data
    },
    async testConnection(provider: ModelProvider) {
      const { data } = await http.post<{ ok: boolean; message: string }>(
        '/models/test',
        { provider },
      )
      return data
    },
  },
})
