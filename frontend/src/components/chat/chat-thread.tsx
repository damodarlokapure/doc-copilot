import { useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { useLocation, useNavigate, useOutletContext, useParams } from 'react-router-dom'
import { DefaultChatTransport } from 'ai'
import { useChat } from '@ai-sdk/react'
import type { UIMessage } from 'ai'
import { ArrowUp, Bot, LoaderCircle, Square, UserRound } from 'lucide-react'

import { Button } from '@/components/ui/button'
import type { ChatOutletContext } from '@/components/chat/chat-layout'
import { CitationChips } from '@/components/chat/citation-chips'
import { MarkdownContent } from '@/components/chat/markdown-content'
import { PipelineStatus } from '@/components/chat/pipeline-status'
import { SourcePassagePanel } from '@/components/chat/source-passage-panel'
import { extractCitations, extractLatestStatus } from '@/lib/citations'
import type { CitationData } from '@/lib/citations'
import { chatApi } from '@/lib/chat-api'
import type { ChatThreadDetail } from '@/lib/chat-api'
import { env } from '@/lib/env'
import { supabase } from '@/lib/supabase'

function messageText(message: UIMessage) {
  return message.parts
    .filter((part) => part.type === 'text')
    .map((part) => part.text)
    .join('')
}

function persistedMessages(thread: ChatThreadDetail): UIMessage[] {
  return thread.messages.map((message) => ({
    id: message.id,
    role: message.role,
    parts: message.parts.filter(
      (part) =>
        (part.type === 'text' && typeof part.text === 'string') ||
        part.type === 'data-citation',
    ) as UIMessage['parts'],
  }))
}

function ChatThreadSession({ threadId }: { threadId: string }) {
  const { refreshThreads } = useOutletContext<ChatOutletContext>()
  const location = useLocation()
  const navigate = useNavigate()
  const navigationState = location.state as { initialPrompt?: unknown } | null
  const initialPrompt = typeof navigationState?.initialPrompt === 'string' ? navigationState.initialPrompt : ''
  const [thread, setThread] = useState<ChatThreadDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [input, setInput] = useState('')
  const [selectedCitation, setSelectedCitation] = useState<CitationData | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const startedPrompt = useRef(false)
  const transport = useMemo(
    () => new DefaultChatTransport({
      api: `${env.apiBaseUrl}/chat/stream`,
      fetch: async (input, init) => {
        const { data, error } = await supabase.auth.getSession()
        if (error) throw error
        const token = data.session?.access_token
        const headers = new Headers(init?.headers)
        if (token) headers.set('Authorization', `Bearer ${token}`)
        return fetch(input, { ...init, headers })
      },
      body: { threadId },
    }),
    [threadId],
  )
  const {
    messages,
    setMessages,
    sendMessage,
    status,
    error,
    clearError,
    stop,
  } = useChat({
    id: threadId,
    transport,
    onFinish: () => void refreshThreads(),
  })
  const busy = status === 'submitted' || status === 'streaming'
  const lastAssistantMessage = [...messages].reverse().find((m) => m.role === 'assistant')
  const liveStatus = lastAssistantMessage ? extractLatestStatus(lastAssistantMessage.parts) : null

  useEffect(() => {
    let active = true
    void chatApi.getThread(threadId).then(
      (data) => {
        if (active) {
          setThread(data)
          setMessages(persistedMessages(data))
        }
      },
      (cause: unknown) => {
        if (active) setLoadError(cause instanceof Error ? cause.message : 'Could not load this conversation.')
      },
    ).finally(() => {
      if (active) setLoading(false)
    })
    return () => { active = false }
  }, [setMessages, threadId])

  useEffect(() => {
    scrollRef.current?.scrollIntoView({ behavior: busy ? 'smooth' : 'auto', block: 'end' })
  }, [messages, busy])

  useEffect(() => {
    if (!initialPrompt || loading || !thread || messages.length > 0 || startedPrompt.current) return
    startedPrompt.current = true
    navigate(`/app/${threadId}`, { replace: true, state: null })
    void sendMessage({ text: initialPrompt })
  }, [initialPrompt, loading, messages.length, navigate, sendMessage, thread, threadId])

  async function submitMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = input.trim()
    if (!text || busy || loading || loadError) return
    setInput('')
    clearError()
    try {
      await sendMessage({ text })
    } catch {
      setInput(text)
    }
  }

  function handleInputKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }

  if (loading) {
    return <div className="flex flex-1 items-center justify-center gap-2 text-sm text-muted-foreground"><LoaderCircle className="size-4 animate-spin" /> Loading conversation…</div>
  }
  if (loadError || !thread) {
    return <section className="m-auto max-w-lg px-6 text-center"><h1 className="text-lg font-semibold">Conversation unavailable</h1><p className="mt-2 text-sm text-destructive" role="alert">{loadError || 'This conversation could not be found.'}</p></section>
  }

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden">
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-17 shrink-0 items-center justify-between border-b px-6 sm:px-8">
          <div className="min-w-0">
            <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">Driftwood Capital · SEC Filings</p>
            <h1 className="truncate text-sm font-medium">{thread.title || 'New conversation'}</h1>
          </div>
          <span className="hidden items-center gap-1.5 rounded-full border bg-card px-2.5 py-1 text-[11px] text-muted-foreground sm:flex"><span className="size-1.5 rounded-full bg-emerald-500" /> Filings assistant</span>
        </header>

        <section aria-label="Conversation messages" className="min-h-0 flex-1 overflow-y-auto px-4 sm:px-8">
          <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col gap-7 py-8">
            {messages.length === 0 && (
              <div className="m-auto max-w-md text-center">
                <div className="mx-auto mb-4 flex size-11 items-center justify-center rounded-xl bg-muted"><Bot className="size-5 text-muted-foreground" /></div>
                <h2 className="text-base font-semibold">Start your research</h2>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">Ask a question about the SEC filings in your corpus. Answers are grounded with clickable citations.</p>
              </div>
            )}

            {messages.map((message) => {
              const isUser = message.role === 'user'
              const text = messageText(message)
              const citations = isUser ? [] : extractCitations(message.parts)
              if (!text) return null
              return (
                <article className={`flex gap-3 ${isUser ? 'flex-row-reverse' : ''}`} key={message.id}>
                  <div className={`mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full ${isUser ? 'bg-primary text-primary-foreground' : 'border bg-card text-muted-foreground'}`}>
                    {isUser ? <UserRound className="size-4" /> : <Bot className="size-4" />}
                  </div>
                  <div className={`min-w-0 max-w-[85%] ${isUser ? 'text-right' : ''}`}>
                    <p className="mb-1.5 text-[11px] font-medium text-muted-foreground">{isUser ? 'You' : 'Document Copilot'}</p>
                    <div className={`rounded-2xl px-4 py-3 text-sm leading-6 ${isUser ? 'whitespace-pre-wrap rounded-tr-md bg-primary text-primary-foreground' : 'rounded-tl-md border bg-card'}`}>
                      {isUser ? text : <MarkdownContent content={text} />}
                    </div>
                    {!isUser && (
                      <CitationChips
                        citations={citations}
                        selectedChunkId={selectedCitation?.chunkId ?? null}
                        onSelect={setSelectedCitation}
                      />
                    )}
                  </div>
                </article>
              )
            })}

            {busy && (
              <div className="flex items-center gap-3" role="status" aria-live="polite">
                <div className="flex size-8 items-center justify-center rounded-full border bg-card text-muted-foreground"><Bot className="size-4" /></div>
                <PipelineStatus status={liveStatus} />
              </div>
            )}
            <div ref={scrollRef} />
          </div>
        </section>

        <div className="shrink-0 px-4 pb-5 pt-3 sm:px-8 sm:pb-7">
          <div className="mx-auto max-w-3xl">
            {(error || status === 'error') && (
              <div className="mb-3 flex items-center justify-between gap-3 rounded-lg border border-destructive/25 bg-destructive/5 px-3 py-2 text-xs text-destructive" role="alert">
                <span>{error?.message || 'The response could not be completed. Your message may not have been saved.'}</span>
                <button className="shrink-0 underline underline-offset-2" onClick={clearError} type="button">Dismiss</button>
              </div>
            )}
            <form className="rounded-2xl border bg-card p-2 shadow-sm transition focus-within:border-ring focus-within:ring-2 focus-within:ring-ring/15" onSubmit={(event) => void submitMessage(event)}>
              <label className="sr-only" htmlFor="chat-input">Ask about company filings</label>
              <textarea
                className="max-h-40 min-h-12 w-full resize-y bg-transparent px-3 py-2 text-sm leading-6 outline-none placeholder:text-muted-foreground/70"
                disabled={busy || loading}
                id="chat-input"
                onChange={(event) => setInput(event.target.value)}
                onKeyDown={handleInputKeyDown}
                placeholder="Ask a question about company filings…"
                value={input}
                rows={2}
              />
              <div className="flex items-center justify-between px-2 pb-1">
                <p className="text-[10px] text-muted-foreground">Enter to send · Shift + Enter for a new line</p>
                {busy ? (
                  <Button aria-label="Stop response" className="size-8" onClick={() => void stop()} size="icon" type="button" variant="secondary"><Square className="size-3.5 fill-current" /></Button>
                ) : (
                  <Button aria-label="Send message" className="size-8" disabled={!input.trim() || loading} size="icon" type="submit"><ArrowUp className="size-4" /></Button>
                )}
              </div>
            </form>
            <p className="mt-2 text-center text-[10px] text-muted-foreground">AI responses can be inaccurate. Check important information against the source filing.</p>
          </div>
        </div>
      </div>

      <SourcePassagePanel citation={selectedCitation} onClose={() => setSelectedCitation(null)} />
    </div>
  )
}

export function ChatThread() {
  const { threadId } = useParams()
  if (!threadId) return null
  return <ChatThreadSession key={threadId} threadId={threadId} />
}
