import axios from 'axios'

export const http = axios.create({
  baseURL: '/api',
  timeout: 60_000,
})

export function setApiErrorHandler(handler: (msg: string) => void) {
  http.interceptors.response.use(
    (res) => res,
    (err) => {
      const msg = err?.response?.data?.detail ?? err.message ?? '请求失败'
      handler(msg)
      return Promise.reject(err)
    },
  )
}
