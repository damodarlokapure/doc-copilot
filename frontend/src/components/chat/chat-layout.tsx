import { useCallback, useEffect, useState } from 'react'
import { NavLink, Outlet, useNavigate, useParams } from 'react-router-dom'
import type { Session } from '@supabase/supabase-js'
import { LogOut, MessageSquare, MessageSquarePlus, Moon, Sparkles, Sun, Trash2 } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { api } from '@/lib/api'
import { chatApi } from '@/lib/chat-api'
import type { ChatThreadSummary } from '@/lib/chat-api'
import { supabase } from '@/lib/supabase'

export interface ChatOutletContext {
  refreshThreads: () => Promise<void>
  threads: ChatThreadSummary[]
}

function threadLabel(thread: ChatThreadSummary) {
  return thread.title?.trim() || 'New conversation'
}

function ThreadList({
  threads,
  onDelete,
}: {
  threads: ChatThreadSummary[]
  onDelete: (threadId: string) => void
}) {
  if (threads.length === 0) {
    return <p className="px-3 py-2 text-xs leading-5 text-sidebar-foreground/55">Your conversations will appear here.</p>
  }

  return (
    <nav aria-label="Past conversations" className="space-y-1">
      {threads.map((thread) => (
        <div key={thread.id} className="group relative flex items-center">
          <NavLink
            className={({ isActive }) =>
              `flex min-w-0 flex-1 items-center gap-2.5 rounded-lg py-2 pl-3 pr-8 text-sm transition ${isActive ? 'bg-sidebar-accent font-medium text-sidebar-accent-foreground' : 'text-sidebar-foreground/75 hover:bg-sidebar-accent/70 hover:text-sidebar-foreground'}`
            }
            to={`/app/${thread.id}`}
          >
            <MessageSquare className="size-4 shrink-0 opacity-60" />
            <span className="truncate">{threadLabel(thread)}</span>
          </NavLink>
          <button
            type="button"
            aria-label={`Delete ${threadLabel(thread)}`}
            onClick={(event) => {
              event.preventDefault()
              event.stopPropagation()
              onDelete(thread.id)
            }}
            className="absolute right-1.5 rounded p-1 text-sidebar-foreground/45 opacity-0 transition hover:bg-destructive/15 hover:text-destructive group-hover:opacity-100 focus:opacity-100"
          >
            <Trash2 className="size-3.5" />
          </button>
        </div>
      ))}
    </nav>
  )
}

export function ChatLayout({ session }: { session: Session }) {
  const navigate = useNavigate()
  const { threadId: activeThreadId } = useParams()
  const [threads, setThreads] = useState<ChatThreadSummary[]>([])
  const [listError, setListError] = useState('')
  const [loadingThreads, setLoadingThreads] = useState(true)
  const [creating, setCreating] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<ChatThreadSummary | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [identityMessage, setIdentityMessage] = useState('')
  const [darkMode, setDarkMode] = useState(() => {
    if (typeof window === 'undefined') return false
    const stored = window.localStorage.getItem('theme')
    return stored ? stored === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches
  })

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode)
    window.localStorage.setItem('theme', darkMode ? 'dark' : 'light')
  }, [darkMode])

  const refreshThreads = useCallback(async () => {
    setListError('')
    try {
      setThreads(await chatApi.listThreads())
    } catch (error) {
      setListError(error instanceof Error ? error.message : 'Could not load conversations.')
    } finally {
      setLoadingThreads(false)
    }
  }, [])

  useEffect(() => {
    void chatApi.listThreads().then(
      (data) => {
        setThreads(data)
        setListError('')
      },
      (error: unknown) => setListError(error instanceof Error ? error.message : 'Could not load conversations.'),
    ).finally(() => setLoadingThreads(false))
    void api.get<{ id: string; email: string | null }>('/auth/me').then(
      (user) => setIdentityMessage(`Verified ${user.email ?? 'account'}`),
      () => setIdentityMessage('Workspace connection needs attention'),
    )
  }, [refreshThreads])

  async function createThread() {
    setCreating(true)
    try {
      const thread = await chatApi.createThread()
      await refreshThreads()
      navigate(`/app/${thread.id}`)
    } catch (error) {
      setListError(error instanceof Error ? error.message : 'Could not create a conversation.')
    } finally {
      setCreating(false)
    }
  }

  async function confirmDeleteThread() {
    if (!pendingDelete) return
    setDeleting(true)
    const targetId = pendingDelete.id
    try {
      await chatApi.deleteThread(targetId)
      setPendingDelete(null)
      await refreshThreads()
      if (activeThreadId === targetId) {
        navigate('/app', { replace: true })
      }
    } catch (error) {
      setListError(error instanceof Error ? error.message : 'Could not delete conversation.')
    } finally {
      setDeleting(false)
    }
  }

  async function signOut() {
    await supabase.auth.signOut()
    navigate('/login', { replace: true })
  }

  return (
    <div className="flex h-svh min-h-130 bg-background text-foreground">
      <aside className="flex w-68 shrink-0 flex-col border-r bg-sidebar text-sidebar-foreground max-md:w-55 max-sm:hidden">
        <div className="flex items-center justify-between gap-2 px-5 py-5">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex size-9 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-neutral-900 p-1 shadow-sm ring-1 ring-white/10">
              <img alt="Driftwood Capital" className="size-full object-contain" src="/driftwood-logo.png" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold tracking-tight">Document Copilot</p>
              <p className="text-[11px] text-sidebar-foreground/55">Driftwood Capital · Research</p>
            </div>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            onClick={() => setDarkMode((prev) => !prev)}
            aria-label={darkMode ? 'Switch to light mode' : 'Switch to dark mode'}
          >
            {darkMode ? <Sun className="size-4" /> : <Moon className="size-4" />}
          </Button>
        </div>

        <div className="px-3 pb-5">
          <Button className="h-10 w-full justify-start gap-2.5 rounded-lg shadow-sm" disabled={creating} onClick={() => void createThread()}>
            <MessageSquarePlus className="size-4" />
            {creating ? 'Starting…' : 'New conversation'}
          </Button>
        </div>

        <div className="px-5 pb-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-sidebar-foreground/45">
          Recent
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-2">
          {loadingThreads ? (
            <p className="px-3 py-2 text-xs text-sidebar-foreground/55">Loading conversations…</p>
          ) : listError ? (
            <div className="space-y-2 px-3 py-2">
              <p className="text-xs leading-5 text-destructive" role="alert">{listError}</p>
              <button className="text-xs font-medium underline underline-offset-2" onClick={() => void refreshThreads()} type="button">Try again</button>
            </div>
          ) : (
            <ThreadList
              threads={threads}
              onDelete={(id) => {
                const target = threads.find((t) => t.id === id) ?? null
                setPendingDelete(target)
              }}
            />
          )}
        </div>

        <div className="border-t border-sidebar-border p-3">
          <div className="mb-3 flex items-center gap-2.5 rounded-lg px-2 py-2">
            <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-sidebar-accent text-xs font-semibold text-sidebar-accent-foreground">
              {(session.user.email?.[0] ?? 'A').toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-medium">{session.user.email}</p>
              <p className="truncate text-[10px] text-sidebar-foreground/50">{identityMessage || 'Secure workspace'}</p>
            </div>
            <Sparkles className="size-3.5 text-sidebar-foreground/45" />
          </div>
          <Button className="w-full justify-start gap-2 text-sidebar-foreground/65" onClick={() => void signOut()} variant="ghost">
            <LogOut className="size-4" /> Sign out
          </Button>
        </div>
      </aside>

      <main className="flex min-w-0 flex-1 flex-col">
        <div className="hidden items-center justify-between border-b px-4 py-2.5 max-sm:flex">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <span className="flex size-6 items-center justify-center overflow-hidden rounded-md bg-neutral-900 p-0.5 ring-1 ring-white/10">
              <img alt="Driftwood Capital" className="size-full object-contain" src="/driftwood-logo.png" />
            </span>
            Document Copilot
          </div>
          <div className="flex items-center gap-1">
            <details className="relative">
              <summary className="cursor-pointer list-none rounded-lg px-2.5 py-2 text-xs text-muted-foreground hover:bg-muted">History</summary>
              <div className="absolute right-0 top-full z-10 mt-2 max-h-72 w-64 overflow-y-auto rounded-xl border bg-card p-2 shadow-lg">
                <ThreadList
          threads={threads}
          onDelete={(id) => {
            const target = threads.find((t) => t.id === id) ?? null
            setPendingDelete(target)
          }}
        />
              </div>
            </details>
            <Button aria-label="New conversation" className="size-8" disabled={creating} onClick={() => void createThread()} size="icon" variant="ghost"><MessageSquarePlus className="size-4" /></Button>
            <Button aria-label="Sign out" className="size-8" onClick={() => void signOut()} size="icon" variant="ghost"><LogOut className="size-4" /></Button>
          </div>
        </div>
        <Outlet context={{ refreshThreads, threads }} />
      </main>

      {pendingDelete ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-dialog-title"
          onClick={() => !deleting && setPendingDelete(null)}
        >
          <div
            className="w-full max-w-sm rounded-2xl border border-border bg-card p-5 text-card-foreground shadow-xl"
            onClick={(event) => event.stopPropagation()}
          >
            <h2 id="delete-dialog-title" className="text-base font-semibold">
              Delete conversation?
            </h2>
            <p className="mt-2 text-sm text-muted-foreground">
              This will permanently delete{' '}
              <span className="font-medium text-foreground">
                {threadLabel(pendingDelete)}
              </span>{' '}
              and all its messages.
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={deleting}
                onClick={() => setPendingDelete(null)}
              >
                Cancel
              </Button>
              <Button
                type="button"
                variant="destructive"
                disabled={deleting}
                onClick={() => void confirmDeleteThread()}
              >
                {deleting ? 'Deleting…' : 'Delete'}
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  )
}
