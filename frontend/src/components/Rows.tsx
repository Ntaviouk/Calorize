import type { ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'

export function Row({ icon, tint, label, right, onClick, danger, disabled, testId }: { icon: ReactNode; tint: string; label: string; right?: ReactNode; onClick?: () => void; danger?: boolean; disabled?: boolean; testId?: string }) {
  return (
    <button data-testid={testId} onClick={onClick} disabled={disabled} className="flex w-full items-center gap-4 px-5 py-3.5 text-left transition-colors active:bg-card2 disabled:opacity-60">
      <span className="flex h-[44px] w-[44px] shrink-0 items-center justify-center rounded-full" style={{ background: `color-mix(in srgb, ${tint} 16%, transparent)`, color: tint }}>
        {icon}
      </span>
      <span className={`flex-1 text-[16px] font-semibold leading-tight ${danger ? 'text-workout' : ''}`}>{label}</span>
      {right}
      {onClick && !danger && <ChevronRight size={17} className="shrink-0 text-muted" />}
    </button>
  )
}

export function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-8">
      {title && <h2 className="eyebrow mb-3 px-3">{title}</h2>}
      <div className="divide-y divide-line overflow-hidden rounded-card border border-line bg-card">{children}</div>
    </section>
  )
}
