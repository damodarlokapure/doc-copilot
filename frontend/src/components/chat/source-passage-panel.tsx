import { useEffect } from 'react'
import { ExternalLink, X } from 'lucide-react'

import { MarkdownContent } from '@/components/chat/markdown-content'
import { Button } from '@/components/ui/button'
import type { CitationData } from '@/lib/citations'

type SourcePassagePanelProps = {
  citation: CitationData | null
  onClose: () => void
}

export function SourcePassagePanel({ citation, onClose }: SourcePassagePanelProps) {
  useEffect(() => {
    if (!citation) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [citation, onClose])

  if (!citation) return null

  return (
    <aside className="flex h-full w-full max-w-md shrink-0 flex-col border-l border-border bg-card text-card-foreground">
      <div className="flex items-start justify-between gap-3 border-b border-border px-4 py-3.5">
        <div className="min-w-0 space-y-2">
          <div className="flex items-center gap-2">
            <span className="flex size-5 shrink-0 items-center justify-center rounded bg-primary text-[11px] font-semibold text-primary-foreground">
              {citation.citationIndex}
            </span>
            <h2 className="truncate text-sm font-semibold">{citation.company}</h2>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <span className="rounded-md border border-border/80 bg-muted/50 px-2 py-0.5 text-[11px] font-medium">
              {citation.ticker}
            </span>
            <span className="rounded-md border border-border/80 bg-muted/50 px-2 py-0.5 text-[11px]">
              {citation.filingType}
            </span>
            <span className="rounded-md border border-border/80 bg-muted/50 px-2 py-0.5 text-[11px]">
              Filed {citation.filingDate}
            </span>
            {citation.page ? (
              <span className="rounded-md border border-border/80 bg-muted/50 px-2 py-0.5 text-[11px]">
                p.{citation.page}
              </span>
            ) : null}
          </div>
        </div>
        <Button type="button" variant="ghost" size="icon-sm" onClick={onClose} aria-label="Close source panel">
          <X className="size-4" />
        </Button>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4 text-sm">
        {citation.section ? (
          <div className="text-xs font-medium text-muted-foreground">{citation.section}</div>
        ) : null}

        <div className="rounded-xl border border-border/80 bg-background p-3.5">
          <div className="mb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
            Source Passage
          </div>
          <div className="overflow-x-auto text-xs leading-relaxed">
            <MarkdownContent content={citation.excerpt} />
          </div>
        </div>

        <a
          href={citation.sourceUrl}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-primary hover:underline"
        >
          <span>Open filing on SEC EDGAR</span>
          <ExternalLink className="size-3.5" />
        </a>
      </div>
    </aside>
  )
}
