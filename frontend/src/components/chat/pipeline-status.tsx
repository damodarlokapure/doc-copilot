import { Check, Database, FileCheck2, LoaderCircle, Save, Sparkles } from 'lucide-react'

import type { PipelineStatusData } from '@/lib/citations'

const STEPS = [
  { key: 'generating', label: 'Analyze', icon: Sparkles },
  { key: 'retrieving', label: 'Search Filings', icon: Database },
  { key: 'validating', label: 'Verify Citations', icon: FileCheck2 },
  { key: 'saving', label: 'Save', icon: Save },
] as const

function resolveStepIndex(stage: string | undefined): number {
  if (!stage) return 0
  const idx = STEPS.findIndex((s) => s.key === stage)
  return idx >= 0 ? idx : 0
}

export function PipelineStatus({ status }: { status: PipelineStatusData | null }) {
  const activeIndex = resolveStepIndex(status?.stage)
  const label = status?.label ?? 'Analyzing question and searching filings...'

  return (
    <div className="w-full max-w-md rounded-2xl border border-border/80 bg-card px-4 py-3 shadow-xs">
      <div className="flex items-center gap-2 text-xs font-medium text-foreground">
        <LoaderCircle className="size-3.5 shrink-0 animate-spin text-primary" />
        <span>{label}</span>
      </div>

      <div className="mt-3 grid grid-cols-4 gap-1.5">
        {STEPS.map((step, index) => {
          const Icon = step.icon
          const done = index < activeIndex
          const active = index === activeIndex
          return (
            <div
              key={step.key}
              className={`flex flex-col items-center gap-1 rounded-lg border px-1.5 py-1.5 text-center transition-colors ${
                done
                  ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                  : active
                    ? 'border-primary/40 bg-primary/10 text-primary'
                    : 'border-border/50 bg-muted/30 text-muted-foreground/60'
              }`}
            >
              {done ? (
                <Check className="size-3.5" />
              ) : (
                <Icon className={`size-3.5 ${active ? 'animate-pulse' : ''}`} />
              )}
              <span className="text-[10px] font-medium leading-tight">{step.label}</span>
            </div>
          )
        })}
      </div>
    </div>
  )
}
