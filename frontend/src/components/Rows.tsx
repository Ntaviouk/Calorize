import type { ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'

export function Row({ icon, label, right, onClick, danger, disabled, testId }: { icon: ReactNode; label: string; right?: ReactNode; onClick?: () => void; danger?: boolean; disabled?: boolean; testId?: string }) {
  return (
    <button data-testid={testId} onClick={onClick} disabled={disabled} className="flex w-full items-center gap-4 px-4 py-3 text-left transition-colors active:bg-card2 disabled:opacity-60">
      <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-card2 ${danger ? 'text-workout' : 'text-muted'}`}>
        {icon}
      </span>
      <span className={`flex-1 text-[16px] font-medium leading-tight ${danger ? 'text-workout' : ''}`}>{label}</span>
      {right}
      {onClick && !danger && <ChevronRight size={18} className="shrink-0 text-muted" />}
    </button>
  )
}

export function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-6">
      {title && <h2 className="eyebrow mb-2 px-1">{title}</h2>}
      <div className="divide-y divide-line overflow-hidden rounded-card border border-line bg-card">{children}</div>
    </section>
  )
}
