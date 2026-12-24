import { defineStore } from 'pinia'
import { http } from '@/api/client'
import type { Book } from '@/types'

export const useBooksStore = defineStore('books', {
  state: () => ({
    books: [] as Book[],
    loading: false,
    currentBookId: '',
  }),
  actions: {
    setCurrentBookId(id: string) {
      this.currentBookId = id
    },
    async fetchBooks() {
      this.loading = true
      try {
        const { data } = await http.get<Book[]>('/books')
        this.books = data
      } finally {
        this.loading = false
      }
    },
    async importBook(file: File): Promise<string> {
      const form = new FormData()
      form.append('file', file)
      const { data } = await http.post<{ task_id: string }>(
        '/books/import',
        form,
      )
      return data.task_id
    },
    async removeBook(id: string) {
      await http.delete(`/books/${id}`)
      await this.fetchBooks()
    },
  },
})
