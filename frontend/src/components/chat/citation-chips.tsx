import { FileText } from 'lucide-react'

import type { CitationData } from '@/lib/citations'

type CitationChipsProps = {
  citations: CitationData[]
  selectedChunkId: string | null
  onSelect: (citation: CitationData) => void
}

export function CitationChips({ citations, selectedChunkId, onSelect }: CitationChipsProps) {
  if (citations.length === 0) return null

  return (
    <div className="mt-3 flex flex-wrap gap-1.5">
      {citations.map((citation) => {
        const active = selectedChunkId === citation.chunkId
        const pageLabel = citation.page ? `p.${citation.page}` : 'Filing'
        return (
          <button
            key={`${citation.chunkId}-${citation.citationIndex}`}
            type="button"
            onClick={() => onSelect(citation)}
            className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs transition-colors ${
              active
                ? 'border-primary bg-primary/10 text-primary'
                : 'border-border/80 bg-background/70 text-muted-foreground hover:border-primary/50 hover:text-foreground'
            }`}
          >
            <FileText className="size-3 shrink-0" />
            <span className="font-medium">[{citation.citationIndex}]</span>
            <span>
              {citation.ticker} {citation.year} {citation.filingType} · {pageLabel}
            </span>
          </button>
        )
      })}
    </div>
  )
}
