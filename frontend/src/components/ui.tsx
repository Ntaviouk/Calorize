import { useId, useState, type ReactNode, type InputHTMLAttributes, type SelectHTMLAttributes } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'
import { ChevronDown, Minus, Plus, X } from 'lucide-react'
import { useOverlay } from '../lib/overlay'
import { useDragToClose } from '../lib/dragToClose'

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
  return <h1 className="font-display mb-6 mt-2 px-1 text-[34px] font-medium leading-[1.1]">{children}</h1>
}

export function SectionHead({ icon, title, sub, right }: { icon?: ReactNode; title: string; sub?: string; right?: ReactNode }) {
  return (
    <div className="mb-3 mt-8 px-1">
      <div className="flex items-center gap-3">
        {icon && <span className="text-muted">{icon}</span>}
        <h2 className="font-display flex-1 text-[23px] font-medium leading-tight">{title}</h2>
        {right}
      </div>
      {sub && <p className="mt-2 text-sm leading-snug text-muted">{sub}</p>}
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
      {label && <span className="mb-2 block px-1 text-[12px] font-medium text-muted">{label}</span>}
      {children}
    </label>
  )
}

export function TextInput({ className = '', suffix, ...p }: InputHTMLAttributes<HTMLInputElement> & { suffix?: string }) {
  return (
    <div className={`field-focus flex h-11 items-center rounded-input border border-line bg-field px-4 ${className}`}>
      <input className="min-w-0 flex-1 bg-transparent text-sm outline-none" {...p} />
      {suffix && <span className="ml-2 text-xs font-medium text-muted">{suffix}</span>}
    </div>
  )
}

export function Select({ className = '', children, ...p }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <div className={`field-focus relative h-11 rounded-input border border-line bg-field ${className}`}>
      <select className="h-full w-full bg-transparent pl-4 pr-10 text-sm outline-none" {...p}>
        {children}
      </select>
      <ChevronDown size={18} className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 text-muted" />
    </div>
  )
}

export function Stepper({ value, onChange, step = 0.1, min = 0, max = 999, unit, decimals = 1, label, onCommit, testId }: { value: number | null; onChange: (v: number) => void; step?: number; min?: number; max?: number; unit?: string; decimals?: number; label?: string; onCommit?: (v: number) => void; testId?: string }) {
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
      <button type="button" data-testid={testId && `${testId}-minus`} aria-label={label ? `${label} ${t('common.minus')}` : t('common.minus')} className="flex h-12 w-12 shrink-0 items-center justify-center rounded-input border border-line bg-field text-muted transition-transform active:scale-95" onClick={() => bump(-step)}>
        <Minus size={18} />
      </button>
      <div className="field-focus flex h-12 min-w-0 flex-1 items-center justify-center rounded-input border border-line bg-field px-3">
        <input
          inputMode="decimal"
          data-testid={testId}
          aria-label={label}
          value={shown}
          className="w-full min-w-0 bg-transparent font-display text-center text-[28px] font-medium outline-none"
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
        {unit && <span className="ml-2 text-xs font-medium text-muted">{unit}</span>}
      </div>
      <button type="button" data-testid={testId && `${testId}-plus`} aria-label={label ? `${label} ${t('common.plus')}` : t('common.plus')} className="flex h-12 w-12 shrink-0 items-center justify-center rounded-input border border-line bg-field text-muted transition-transform active:scale-95" onClick={() => bump(step)}>
        <Plus size={18} />
      </button>
    </div>
  )
}

export function Segmented<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[] }) {
  return (
    <div className="flex rounded-input border border-line bg-field p-1" role="tablist">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={value === o.value} className={`h-10 flex-1 rounded-chip text-[13px] font-semibold transition-colors ${value === o.value ? 'bg-card2 text-fg shadow-[inset_0_0_0_1px_var(--line-strong)]' : 'text-muted active:text-fg'}`} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Toggle({ checked, onChange, label, testId }: { checked: boolean; onChange: (v: boolean) => void; label: string; testId?: string }) {
  return (
    <button type="button" data-testid={testId} role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)} className={`relative h-8 w-14 shrink-0 rounded-full border transition-colors duration-150 ${checked ? 'border-transparent bg-accent-d' : 'border-line bg-card2'}`}>
      <span className={`absolute left-[3px] top-[3px] h-6 w-6 rounded-full transition-[transform,background-color] duration-200 ease-(--ease-out) ${checked ? 'translate-x-6 bg-on-accent' : 'translate-x-0 bg-muted'}`} />
    </button>
  )
}

/* ---------- overlays ---------- */
export function Sheet({ open, onClose, children, title, tall, noPad, testId }: { open: boolean; onClose: () => void; children: ReactNode; title?: string; tall?: boolean; noPad?: boolean; testId?: string }) {
  useOverlay(open, onClose)
  if (!open) return null
  return createPortal(
    <SheetView onClose={onClose} title={title} tall={tall} noPad={noPad} testId={testId}>
      {children}
    </SheetView>,
    document.body,
  )
}

function SheetView({ onClose, children, title, tall, noPad, testId }: { onClose: () => void; children: ReactNode; title?: string; tall?: boolean; noPad?: boolean; testId?: string }) {
  const id = useId()
  const { sheetRef, overlayRef, bodyRef, handleProps } = useDragToClose(onClose)
  return (
    <div className="fixed inset-0 z-[60] flex items-end justify-center lg:items-center" data-testid={testId} role="dialog" aria-modal="true" aria-labelledby={title ? id : undefined}>
      <div ref={overlayRef} className="anim-fade absolute inset-0 bg-overlay" onClick={onClose} />
      <div ref={sheetRef} className={`anim-sheet relative flex w-full max-w-[365px] flex-col rounded-t-[20px] border border-b-0 border-line bg-card lg:max-w-[520px] lg:rounded-input lg:border-b ${tall ? 'h-[92dvh] lg:h-[min(760px,92dvh)]' : 'max-h-[92dvh]'}`}>
        <div className="shrink-0 touch-none select-none" {...handleProps}>
          <div className="flex justify-center py-3">
            <div className="h-1 w-10 rounded-full bg-fg/20 lg:hidden" />
          </div>
          {title && (
            <h2 id={id} className="font-display px-6 pb-3 text-[24px] font-medium leading-tight">
              {title}
            </h2>
          )}
        </div>
        <div ref={bodyRef} className={`min-h-0 flex-1 overflow-y-auto overscroll-contain ${noPad ? '' : 'px-6'} pb-6 safe-bottom`}>
          {children}
        </div>
      </div>
    </div>
  )
}

export function Modal({ open, onClose, title, children, testId }: { open: boolean; onClose: () => void; title: string; children: ReactNode; testId?: string }) {
  const { t } = useTranslation()
  useOverlay(open, onClose)
  if (!open) return null
  return createPortal(
    <div className="anim-fade fixed inset-0 z-[60] flex items-center justify-center bg-overlay p-4" data-testid={testId} role="dialog" aria-modal="true" aria-label={title} onClick={onClose}>
      <div className="max-h-[90dvh] w-full max-w-[350px] overflow-y-auto lg:max-w-[440px] overscroll-contain rounded-card border border-line bg-card p-6" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center">
          <h2 className="font-display flex-1 text-[24px] font-medium leading-tight">{title}</h2>
          <button aria-label={t('common.close')} onClick={onClose} className="flex h-10 w-10 items-center justify-center rounded-full border border-line bg-card2 transition-transform active:scale-95 lg:hover:border-line2">
            <X size={18} />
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
      {open && <span className="anim-fade mt-3 block rounded-input border border-line bg-field p-4 text-xs leading-relaxed text-muted">{children}</span>}
    </span>
  )
}

export function ProgressBar({ pct, color, className = '', height = 10 }: { pct: number; color?: string; className?: string; height?: number }) {
  return (
    <div className={`overflow-hidden rounded-full bg-card2 shadow-[inset_0_0_0_1px_var(--line)] ${className}`} style={{ height }} role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}>
      <div className="h-full w-full origin-left transition-transform duration-300 ease-(--ease-out)" style={{ transform: `scaleX(${Math.min(100, Math.max(0, pct)) / 100})`, background: color ?? 'var(--accent)' }} />
    </div>
  )
}
