import type { UIMessage } from 'ai'

export type CitationData = {
  chunkId: string
  citationIndex: number
  ticker: string
  company: string
  filingType: string
  filingDate: string
  year: number
  page: string | null
  section: string | null
  sourceUrl: string
  excerpt: string
}

export type PipelineStatusData = {
  stage: string
  label: string
}

export function extractCitations(parts: UIMessage['parts']): CitationData[] {
  const citations: CitationData[] = []
  for (const part of parts) {
    if (part.type === 'data-citation' && 'data' in part && part.data && typeof part.data === 'object') {
      const data = part.data as Partial<CitationData>
      if (typeof data.chunkId === 'string' && typeof data.citationIndex === 'number') {
        citations.push(data as CitationData)
      }
    }
  }
  return citations.sort((a, b) => a.citationIndex - b.citationIndex)
}

export function extractLatestStatus(parts: UIMessage['parts']): PipelineStatusData | null {
  for (let i = parts.length - 1; i >= 0; i -= 1) {
    const part = parts[i]
    if (part.type === 'data-status' && 'data' in part && part.data && typeof part.data === 'object') {
      const data = part.data as Partial<PipelineStatusData>
      if (typeof data.stage === 'string' && typeof data.label === 'string') {
        return { stage: data.stage, label: data.label }
      }
    }
  }
  return null
}
