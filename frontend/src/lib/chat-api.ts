import { api } from '@/lib/api'

export interface ChatThreadSummary {
  id: string
  title: string | null
  created_at: string
  updated_at: string
}

export interface ChatStoredMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  created_at: string
  parts: Array<{ type: string; text?: string }>
}

export interface ChatThreadDetail extends ChatThreadSummary {
  messages: ChatStoredMessage[]
}

export const chatApi = {
  listThreads(): Promise<ChatThreadSummary[]> {
    return api.get('/chat/threads')
  },

  createThread(title?: string): Promise<ChatThreadSummary> {
    return api.post('/chat/threads', { title: title ?? null })
  },

  getThread(threadId: string): Promise<ChatThreadDetail> {
    return api.get(`/chat/threads/${threadId}`)
  },

  deleteThread(threadId: string): Promise<void> {
    return api.delete(`/chat/threads/${threadId}`)
  },
}
