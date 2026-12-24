export interface SSEEvent {
  event: string
  data: unknown
}

export interface SSEOptions {
  onEvent?: (event: SSEEvent) => void
  onDone?: () => void
  onError?: (err: Error) => void
}

/**
 * 用 fetch + ReadableStream 消费后端 SSE 流。
 * 后端事件格式：`data: {"event": "...", "data": ...}\n\n`
 */
export async function streamSSE(
  url: string,
  body: unknown,
  opts: SSEOptions = {},
): Promise<void> {
  const res = await fetch(`/api${url}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

  if (!res.ok || !res.body) {
    throw new Error(`HTTP ${res.status}`)
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  const handleLine = (line: string) => {
    const trimmed = line.trim()
    if (!trimmed.startsWith('data:')) return
    const payload = trimmed.slice(5).trim()
    if (payload === '[DONE]') {
      opts.onDone?.()
      return
    }
    try {
      const parsed = JSON.parse(payload) as SSEEvent
      opts.onEvent?.(parsed)
    } catch {
      // 忽略无法解析的行
    }
  }

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      lines.forEach(handleLine)
    }
    if (buffer.trim()) handleLine(buffer)
    opts.onDone?.()
  } catch (err) {
    opts.onError?.(err as Error)
  }
}
