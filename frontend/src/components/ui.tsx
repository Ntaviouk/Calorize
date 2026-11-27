import { useEffect, useId, useRef, useState, type ReactNode, type InputHTMLAttributes, type SelectHTMLAttributes } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'
import { ChevronDown, Minus, Plus, X } from 'lucide-react'

export function Card({ className = '', children, ...p }: { className?: string; children: ReactNode } & React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={`rounded-card border border-line bg-card ${className}`} {...p}>
      {children}
    </div>
  )
}

export function Skeleton({ className = '', style }: { className?: string; style?: React.CSSProperties }) {
  return <div className={`skeleton ${className}`} style={style} aria-hidden />
}

export function PageTitle({ children }: { children: ReactNode }) {
  return <h1 className="mb-5 mt-2 px-1 text-[26px] font-extrabold leading-tight tracking-tight">{children}</h1>
}

export function SectionHead({ icon, title, sub, right }: { icon?: ReactNode; title: string; sub?: string; right?: ReactNode }) {
  return (
    <div className="mb-4 mt-10 px-1">
      <div className="flex items-center gap-3">
        {icon && <span className="text-muted">{icon}</span>}
        <h2 className="flex-1 text-[16.5px] font-extrabold leading-tight">{title}</h2>
        {right}
      </div>
      {sub && <p className="mt-2 text-[13px] leading-snug text-muted">{sub}</p>}
    </div>
  )
}

export function Spinner({ size = 18 }: { size?: number }) {
  return <span className="inline-block animate-spin rounded-full border-2 border-current border-t-transparent" style={{ width: size, height: size }} role="progressbar" aria-label="loading" />
}

/* ---------- inputs ---------- */
export function Field({ label, children, className = '' }: { label?: string; children: ReactNode; className?: string }) {
  return (
    <label className={`block ${className}`}>
      {label && <span className="mb-2 block px-1 text-[11.5px] font-semibold text-muted">{label}</span>}
      {children}
    </label>
  )
}

export function TextInput({ className = '', suffix, ...p }: InputHTMLAttributes<HTMLInputElement> & { suffix?: string }) {
  return (
    <div className={`field-focus flex h-[42.5px] items-center rounded-input bg-field px-4 ${className}`}>
      <input className="min-w-0 flex-1 bg-transparent text-[13.5px] outline-none" {...p} />
      {suffix && <span className="ml-2 text-[11.5px] font-semibold text-muted">{suffix}</span>}
    </div>
  )
}

export function Select({ className = '', children, ...p }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <div className={`field-focus relative h-[42.5px] rounded-input bg-field ${className}`}>
      <select className="h-full w-full bg-transparent pl-4 pr-10 text-[13.5px] outline-none" {...p}>
        {children}
      </select>
      <ChevronDown size={14} className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 text-muted" />
    </div>
  )
}

export function Stepper({ value, onChange, step = 0.1, min = 0, max = 999, unit, decimals = 1, label, onCommit }: { value: number | null; onChange: (v: number) => void; step?: number; min?: number; max?: number; unit?: string; decimals?: number; label?: string; onCommit?: (v: number) => void }) {
  const { t } = useTranslation()
  const [text, setText] = useState<string | null>(null)
  const clamp = (v: number) => Math.min(max, Math.max(min, Math.round(v * 10 ** decimals) / 10 ** decimals))
  const bump = (d: number) => {
    const v = clamp((value ?? min) + d)
    onChange(v)
    onCommit?.(v)
  }
  const shown = text ?? (value == null ? '' : String(value))
  return (
    <div className="flex items-center gap-2">
      <button type="button" aria-label={label ? `${label} ${t('common.minus')}` : t('common.minus')} className="flex h-[51.5px] w-[53px] shrink-0 items-center justify-center rounded-[22px] bg-field text-muted active:scale-95" onClick={() => bump(-step)}>
        <Minus size={16} />
      </button>
      <div className="field-focus flex h-[51.5px] min-w-0 flex-1 items-center justify-center rounded-[22px] bg-field px-3">
        <input
          inputMode="decimal"
          aria-label={label}
          value={shown}
          className="w-full min-w-0 bg-transparent text-center text-[23px] font-extrabold outline-none"
          onChange={(e) => {
            setText(e.target.value)
            const v = parseFloat(e.target.value.replace(',', '.'))
            if (!Number.isNaN(v)) onChange(v)
          }}
          onBlur={() => {
            const v = parseFloat((text ?? '').replace(',', '.'))
            setText(null)
            if (!Number.isNaN(v)) {
              const c = clamp(v)
              onChange(c)
              onCommit?.(c)
            }
          }}
        />
        {unit && <span className="ml-2 text-[11.5px] font-semibold text-muted">{unit}</span>}
      </div>
      <button type="button" aria-label={label ? `${label} ${t('common.plus')}` : t('common.plus')} className="flex h-[51.5px] w-[53px] shrink-0 items-center justify-center rounded-[22px] bg-field text-muted active:scale-95" onClick={() => bump(step)}>
        <Plus size={16} />
      </button>
    </div>
  )
}

export function Segmented<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[] }) {
  return (
    <div className="flex rounded-[18px] bg-field p-1" role="tablist">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={value === o.value} className={`h-12 flex-1 rounded-[14px] text-[13px] font-bold transition-colors ${value === o.value ? 'bg-card2 text-fg' : 'text-muted'}`} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)} className={`relative h-8 w-14 shrink-0 rounded-full transition-colors ${checked ? 'bg-accent' : 'bg-card2'}`}>
      <span className={`absolute top-1 h-6 w-6 rounded-full bg-white transition-all ${checked ? 'left-7' : 'left-1'}`} />
    </button>
  )
}

/* ---------- overlays ---------- */
export function useLockScroll(active: boolean) {
  useEffect(() => {
    if (!active) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prev
    }
  }, [active])
}

export function Sheet({ open, onClose, children, title, tall, noPad }: { open: boolean; onClose: () => void; children: ReactNode; title?: string; tall?: boolean; noPad?: boolean }) {
  const id = useId()
  const [dragY, setDragY] = useState(0)
  const start = useRef<number | null>(null)
  useLockScroll(open)
  useEffect(() => {
    if (!open) return
    const h = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [open, onClose])
  if (!open) return null
  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-end justify-center" role="dialog" aria-modal="true" aria-labelledby={title ? id : undefined}>
      <div className="anim-fade absolute inset-0 bg-black/60" onClick={onClose} />
      <div
        className={`anim-sheet relative flex w-full max-w-[365px] flex-col rounded-t-[32px] border border-b-0 border-line bg-card ${tall ? 'h-[92dvh]' : 'max-h-[92dvh]'}`}
        style={{ transform: dragY ? `translateY(${dragY}px)` : undefined, transition: dragY ? 'none' : 'transform .2s' }}
      >
        <div
          className="flex shrink-0 touch-none justify-center py-3"
          onPointerDown={(e) => {
            start.current = e.clientY
            ;(e.target as HTMLElement).setPointerCapture(e.pointerId)
          }}
          onPointerMove={(e) => start.current != null && setDragY(Math.max(0, e.clientY - start.current))}
          onPointerUp={() => {
            if (dragY > 100) onClose()
            setDragY(0)
            start.current = null
          }}
        >
          <div className="h-1.5 w-12 rounded-full bg-muted/50" />
        </div>
        {title && (
          <h2 id={id} className="px-6 pb-3 text-[16.5px] font-extrabold">
            {title}
          </h2>
        )}
        <div className={`min-h-0 flex-1 overflow-y-auto ${noPad ? '' : 'px-6'} pb-6 safe-bottom`}>{children}</div>
      </div>
    </div>,
    document.body,
  )
}

export function Modal({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const { t } = useTranslation()
  useLockScroll(open)
  if (!open) return null
  return createPortal(
    <div className="anim-fade fixed inset-0 z-[60] flex items-center justify-center bg-black/60 p-4" role="dialog" aria-modal="true" aria-label={title} onClick={onClose}>
      <div className="max-h-[90dvh] w-full max-w-[349.5px] overflow-y-auto rounded-[28px] border border-line bg-card p-6" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center">
          <h2 className="flex-1 text-[16.5px] font-extrabold">{title}</h2>
          <button aria-label={t('common.close')} onClick={onClose} className="flex h-10 w-10 items-center justify-center rounded-full bg-card2">
            <X size={14} />
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  )
}

/** Small "(i)" / "Що це?" explainer popover. */
export function Explain({ children, label, className = '' }: { children: ReactNode; label: ReactNode; className?: string }) {
  const [open, setOpen] = useState(false)
  return (
    <span className={className}>
      <button type="button" aria-expanded={open} className="text-muted underline decoration-1 underline-offset-4" onClick={() => setOpen((o) => !o)}>
        {label}
      </button>
      {open && <span className="anim-fade mt-3 block rounded-2xl bg-field p-4 text-[11.5px] leading-relaxed text-muted">{children}</span>}
    </span>
  )
}

export function ProgressBar({ pct, color, className = '', height = 10 }: { pct: number; color?: string; className?: string; height?: number }) {
  return (
    <div className={`overflow-hidden rounded-full bg-card2 ${className}`} style={{ height }} role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}>
      <div className="h-full rounded-full transition-all duration-500" style={{ width: `${Math.min(100, Math.max(0, pct))}%`, background: color ?? 'linear-gradient(90deg,#eab308,#d97706)' }} />
    </div>
  )
}
