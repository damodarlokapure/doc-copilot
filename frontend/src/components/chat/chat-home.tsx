import { useState } from 'react'
import { useNavigate, useOutletContext } from 'react-router-dom'
import { ArrowUpRight, FileSearch, Plus } from 'lucide-react'

import { Button } from '@/components/ui/button'
import type { ChatOutletContext } from '@/components/chat/chat-layout'
import { chatApi } from '@/lib/chat-api'

const starters = [
  { icon: FileSearch, title: 'Compare company disclosures', prompt: 'Compare recent revenue disclosures across major technology companies.' },
  { icon: FileSearch, title: 'Explore a filing', prompt: 'Summarize the key business risks in the latest annual filing.' },
  { icon: FileSearch, title: 'Trace a trend', prompt: 'How has the company described its operating expenses over time?' },
]

export function ChatHome() {
  const navigate = useNavigate()
  const { refreshThreads } = useOutletContext<ChatOutletContext>()
  const [creating, setCreating] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')

  async function startConversation(initialPrompt?: string) {
    setCreating(true)
    setErrorMessage('')
    try {
      const thread = await chatApi.createThread(initialPrompt)
      await refreshThreads()
      navigate(`/app/${thread.id}`, { state: initialPrompt ? { initialPrompt } : null })
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : 'Could not start a conversation.')
    } finally {
      setCreating(false)
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col items-center justify-center overflow-y-auto px-6 py-12">
      <div className="w-full max-w-3xl">
        <div className="mx-auto mb-8 flex size-14 items-center justify-center overflow-hidden rounded-2xl bg-neutral-900 p-2 shadow-sm ring-1 ring-white/10">
          <img alt="Driftwood Capital" className="size-full object-contain" src="/driftwood-logo.png" />
        </div>
        <div className="mb-10 text-center">
          <p className="mb-3 text-xs font-semibold uppercase tracking-[0.2em] text-primary">Research, grounded in filings</p>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">What would you like to understand?</h1>
          <p className="mx-auto mt-3 max-w-xl text-sm leading-6 text-muted-foreground">
            Ask questions about company filings and explore the evidence with a focused research conversation.
          </p>
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          {starters.map(({ icon: Icon, title, prompt }) => (
            <button
              className="group rounded-xl border bg-card p-4 text-left transition hover:border-primary/40 hover:shadow-sm"
              key={title}
              disabled={creating}
              onClick={() => void startConversation(prompt)}
              type="button"
            >
              <span className="mb-5 flex size-8 items-center justify-center rounded-lg bg-muted text-muted-foreground group-hover:text-primary">
                <Icon className="size-4" />
              </span>
              <span className="block text-sm font-medium">{title}</span>
              <span className="mt-1 block text-xs leading-5 text-muted-foreground">{prompt}</span>
            </button>
          ))}
        </div>

        <div className="mt-6 flex justify-center">
          <Button className="gap-2" disabled={creating} onClick={() => void startConversation()}>
            <Plus className="size-4" />
            {creating ? 'Starting conversation…' : 'Start a conversation'}
            <ArrowUpRight className="ml-1 size-4 opacity-60" />
          </Button>
        </div>
        {errorMessage && <p className="mt-4 text-center text-sm text-destructive" role="alert">{errorMessage}</p>}
        <p className="mt-8 text-center text-xs text-muted-foreground">Answers are based on available filings. Verify important claims in the source documents.</p>
      </div>
    </div>
  )
}
