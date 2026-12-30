import { lazy, Suspense, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import type { Session } from '@supabase/supabase-js'

import { Button } from '@/components/ui/button'
import { ChatLayout } from '@/components/chat/chat-layout'
import { supabase } from '@/lib/supabase'

const ChatHome = lazy(() => import('@/components/chat/chat-home').then((module) => ({ default: module.ChatHome })))
const ChatThread = lazy(() => import('@/components/chat/chat-thread').then((module) => ({ default: module.ChatThread })))

type AuthMode = 'sign-in' | 'sign-up'

function AuthPage({ mode }: { mode: AuthMode }) {
  const navigate = useNavigate()
  const isSignUp = mode === 'sign-up'
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [pending, setPending] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')
  const [notice, setNotice] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPending(true)
    setErrorMessage('')
    setNotice('')

    const result = isSignUp
      ? await supabase.auth.signUp({
          email,
          password,
          options: { emailRedirectTo: `${window.location.origin}/login` },
        })
      : await supabase.auth.signInWithPassword({ email, password })

    setPending(false)
    if (result.error) {
      setErrorMessage(result.error.message)
      return
    }

    if (isSignUp && !result.data.session) {
      setNotice('Check your email for a confirmation link, then return here to sign in.')
      return
    }

    navigate('/app', { replace: true })
  }

  return (
    <main className="flex min-h-svh items-center justify-center bg-muted/40 px-4 py-10">
      <section className="w-full max-w-md rounded-2xl border bg-card p-8 text-card-foreground shadow-sm sm:p-10">
        <div className="mb-8 space-y-2">
          <p className="text-sm font-medium text-primary">Document Copilot</p>
          <h1 className="text-3xl font-semibold tracking-tight">
            {isSignUp ? 'Create your account' : 'Welcome back'}
          </h1>
          <p className="text-sm text-muted-foreground">
            {isSignUp
              ? 'Sign up with your work email to get started.'
              : 'Sign in to continue to your workspace.'}
          </p>
        </div>

        <form className="space-y-5" onSubmit={handleSubmit}>
          <label className="block space-y-2 text-sm font-medium" htmlFor="email">
            Email
            <input
              id="email"
              autoComplete="email"
              className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm font-normal outline-none transition focus-visible:ring-2 focus-visible:ring-ring"
              onChange={(event) => setEmail(event.target.value)}
              required
              type="email"
              value={email}
            />
          </label>

          <label className="block space-y-2 text-sm font-medium" htmlFor="password">
            Password
            <input
              id="password"
              autoComplete={isSignUp ? 'new-password' : 'current-password'}
              className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm font-normal outline-none transition focus-visible:ring-2 focus-visible:ring-ring"
              minLength={8}
              onChange={(event) => setPassword(event.target.value)}
              required
              type="password"
              value={password}
            />
          </label>

          {errorMessage && (
            <p className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive" role="alert">
              {errorMessage}
            </p>
          )}
          {notice && (
            <p className="rounded-md bg-primary/10 px-3 py-2 text-sm text-foreground" role="status">
              {notice}
            </p>
          )}

          <Button className="h-10 w-full" disabled={pending} type="submit">
            {pending ? 'Please wait…' : isSignUp ? 'Create account' : 'Sign in'}
          </Button>
        </form>

        <p className="mt-6 text-center text-sm text-muted-foreground">
          {isSignUp ? 'Already have an account?' : 'New to Document Copilot?'}{' '}
          <Link className="font-medium text-primary underline-offset-4 hover:underline" to={isSignUp ? '/login' : '/signup'}>
            {isSignUp ? 'Sign in' : 'Create an account'}
          </Link>
        </p>
      </section>
    </main>
  )
}

function ProtectedWorkspace({ session }: { session: Session }) {
  return (
    <ChatLayout session={session} />
  )
}

function App() {
  const [session, setSession] = useState<Session | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    void supabase.auth.getSession().then(({ data }) => {
      if (active) {
        setSession(data.session)
        setLoading(false)
      }
    })

    const { data: listener } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession)
      setLoading(false)
    })

    return () => {
      active = false
      listener.subscription.unsubscribe()
    }
  }, [])

  if (loading) {
    return <main className="flex min-h-svh items-center justify-center text-sm text-muted-foreground">Loading session…</main>
  }

  return (
    <Routes>
      <Route path="/login" element={session ? <Navigate to="/app" replace /> : <AuthPage mode="sign-in" />} />
      <Route path="/signup" element={session ? <Navigate to="/app" replace /> : <AuthPage mode="sign-up" />} />
      <Route path="/app" element={session ? <ProtectedWorkspace session={session} /> : <Navigate to="/login" replace />}>
        <Route index element={<Suspense fallback={<WorkspaceLoading />}><ChatHome /></Suspense>} />
        <Route path=":threadId" element={<Suspense fallback={<WorkspaceLoading />}><ChatThread /></Suspense>} />
      </Route>
      <Route path="*" element={<Navigate to={session ? '/app' : '/login'} replace />} />
    </Routes>
  )
}

function WorkspaceLoading() {
  return <div className="flex flex-1 items-center justify-center text-sm text-muted-foreground">Loading workspace…</div>
}

export default App
