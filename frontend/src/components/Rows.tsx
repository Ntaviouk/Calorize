import type { ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'

export function Row({ icon, tint, label, right, onClick, danger, disabled }: { icon: ReactNode; tint: string; label: string; right?: ReactNode; onClick?: () => void; danger?: boolean; disabled?: boolean }) {
  return (
    <button onClick={onClick} disabled={disabled} className="flex w-full items-center gap-5 px-5 py-4 text-left disabled:opacity-60">
      <span className="flex h-[45.5px] w-[45.5px] shrink-0 items-center justify-center rounded-full" style={{ background: tint + '26', color: tint }}>
        {icon}
      </span>
      <span className={`flex-1 text-[16.5px] font-semibold leading-tight ${danger ? 'text-workout' : ''}`}>{label}</span>
      {right}
      {onClick && !danger && <ChevronRight size={18} className="shrink-0 text-muted" />}
    </button>
  )
}

export function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-9">
      <h2 className="mb-3 px-3 text-[12px] font-bold tracking-[0.2em] text-muted">{title}</h2>
      <div className="overflow-hidden rounded-[32px] border border-line bg-card py-2">{children}</div>
    </section>
  )
}
