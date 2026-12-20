import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { AlertCircle, CheckCircle2 } from 'lucide-react'
import { ApiError } from '../api/client'
import { useOverlay } from './overlay'

interface ToastItem {
  id: number
  kind: 'ok' | 'err'
  text: string
}
interface Ctx {
  ok: (t: string) => void
  err: (t: string) => void
  error: (e: unknown) => void
  confirm: (msg: string, opts?: { danger?: boolean; okLabel?: string }) => Promise<boolean>
}
const FeedbackCtx = createContext<Ctx>(null as unknown as Ctx)
export const useFeedback = () => useContext(FeedbackCtx)

export function FeedbackProvider({ children }: { children: ReactNode }) {
  const { t } = useTranslation()
  const [toasts, setToasts] = useState<ToastItem[]>([])
  const [dialog, setDialog] = useState<{ msg: string; danger?: boolean; okLabel?: string } | null>(null)
  const resolver = useRef<((v: boolean) => void) | null>(null)
  const idRef = useRef(0)

  const push = useCallback((kind: 'ok' | 'err', text: string) => {
    const id = ++idRef.current
    setToasts((l) => [...l.slice(-2), { id, kind, text }])
    setTimeout(() => setToasts((l) => l.filter((x) => x.id !== id)), 3500)
  }, [])

  const value = useMemo<Ctx>(
    () => ({
      ok: (x) => push('ok', x),
      err: (x) => push('err', x),
      error: (e) => {
        let text = t('errors.generic')
        if (e instanceof ApiError) {
          const k = `errors.${e.detail}`
          const tr = t(k)
          text = tr !== k ? tr : e.detail.startsWith('ai_error') ? e.detail.replace('ai_error:', '').trim() || t('errors.generic') : e.detail || text
        } else if (e instanceof TypeError) text = t('errors.network')
        push('err', text)
      },
      confirm: (msg, opts) =>
        new Promise<boolean>((res) => {
          resolver.current = res
          setDialog({ msg, ...opts })
        }),
    }),
    [push, t],
  )

  const close = (v: boolean) => {
    resolver.current?.(v)
    resolver.current = null
    setDialog(null)
  }
  // Back button / Escape / locked page for the confirm dialog (it can sit on top of other sheets)
  useOverlay(dialog !== null, () => close(false))

  return (
    <FeedbackCtx.Provider value={value}>
      {children}
      <div className="pointer-events-none fixed inset-x-0 top-0 z-[100] lg:left-64 flex flex-col items-center gap-2 px-4" style={{ paddingTop: 'calc(env(safe-area-inset-top) + 12px)' }} role="status" aria-live="polite">
        {toasts.map((x) => (
          <div key={x.id} data-testid="toast" data-kind={x.kind} className="pointer-events-auto flex max-w-[440px] items-center gap-2 rounded-input border border-line2 bg-card px-4 py-3 text-sm font-medium shadow-[0_10px_30px_rgba(0,0,0,0.35)]" style={{ animation: 'toast-in 200ms var(--ease-out)' }}>
            {x.kind === 'ok' ? <CheckCircle2 size={18} className="shrink-0 text-ok" /> : <AlertCircle size={18} className="shrink-0 text-workout" />}
            <span>{x.text}</span>
          </div>
        ))}
      </div>
      {dialog && (
        <div data-testid="confirm-dialog" className="anim-fade fixed inset-0 z-[110] flex items-center justify-center bg-overlay p-6" role="alertdialog" aria-modal="true" onClick={() => close(false)}>
          <div className="w-full max-w-sm rounded-card border border-line2 bg-card p-6" onClick={(e) => e.stopPropagation()}>
            <p className="font-display text-[23px] font-medium leading-snug">{dialog.msg}</p>
            <div className="mt-6 flex gap-3">
              <button data-testid="confirm-cancel" className="btn-ghost flex-1" onClick={() => close(false)}>
                {t('common.cancel')}
              </button>
              <button data-testid="confirm-ok" className={`flex-1 !px-3 leading-tight ${dialog.danger ? 'btn-danger' : 'btn-primary'}`} onClick={() => close(true)} autoFocus>
                {dialog.okLabel ?? t('common.confirm')}
              </button>
            </div>
          </div>
        </div>
      )}
    </FeedbackCtx.Provider>
  )
}
