import { memo, useEffect, useMemo, useRef, type RefObject } from 'react'
import { useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { Check, ChevronDown, ChevronRight, Maximize2, Trash2 } from 'lucide-react'
import { useChatMessages, useClearChat } from '../../api/hooks'
import type { ChatAction, ChatMessage } from '../../api/types'
import { useAppUi } from '../AppUi'
import { useFeedback } from '../../lib/feedback'
import { Skeleton } from '../../components/ui'
import { closeOverlaysThen, useOverlay } from '../../lib/overlay'
import { useDragToClose } from '../../lib/dragToClose'

export function AntoniaAvatar({ size = 40 }: { size?: number }) {
  return (
    <div className="font-display flex shrink-0 items-center justify-center rounded-full border border-sel/30 font-semibold text-sel" style={{ width: size, height: size, fontSize: size * 0.46, background: 'linear-gradient(160deg, var(--accent-d), var(--accent-dd))', color: '#e3cb93' }} aria-hidden>
      AN
    </div>
  )
}

function ActionCard({ a, onNavigate }: { a: ChatAction; onNavigate: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const canShow = !!a.date
  const mealKey = a.meal ? `chat.meal${a.meal}` : null
  const title = a.type === 'food_added' && mealKey ? `${t(mealKey)} +${a.count ?? 1}` : a.label || t(`actions.${a.type}`)
  const body = (
    <>
      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-ok/20 text-ok">
        <Check size={18} strokeWidth={2.6} />
      </span>
      <span className="min-w-0 flex-1 text-left">
        <span className="block truncate text-[13.5px] font-bold">
          {title}
        </span>
        {canShow && <span className="block text-[12px] text-muted">{t('chat.showInDiary')}</span>}
      </span>
      {canShow && <ChevronRight size={16} className="text-muted" />}
    </>
  )
  const cls = 'flex w-full items-center gap-3.5 rounded-card border border-ok/30 bg-accent-dd/40 px-4 py-3 transition-colors active:bg-accent-dd/60'
  if (!canShow) return <div data-testid="chat-action" data-action-type={a.type} className={cls}>{body}</div>
  return (
    <button
      data-testid="chat-action"
      data-action-type={a.type}
      className={cls}
      onClick={() => {
        // drop the sheet's history entry first so Back from the diary doesn't land on a dead entry
        closeOverlaysThen(() => {
          onNavigate()
          navigate(`/?d=${a.date}${a.meal ? `&meal=${a.meal}` : ''}`)
        })
      }}
    >
      {body}
    </button>
  )
}

const Bubble = memo(function Bubble({ m, onNavigate }: { m: ChatMessage; onNavigate: () => void }) {
  if (m.role === 'user') {
    return (
      <div className="flex justify-end">
        <div data-testid="chat-user-msg" className="max-w-[82%] rounded-card rounded-br-md border border-line bg-card2 p-2">
          {m.image_urls.length > 0 && (
            <div data-testid="chat-user-images" className={m.image_urls.length > 1 ? 'mb-1 grid grid-cols-2 gap-1' : 'mb-1'}>
              {m.image_urls.map((u, i) => (
                <img key={u} src={u} alt="" loading="lazy" decoding="async" className={`w-full rounded-input bg-field object-cover ${m.image_urls.length === 1 ? 'aspect-[4/3]' : 'aspect-square'} ${m.image_urls.length % 2 === 1 && i === 0 && m.image_urls.length > 1 ? 'col-span-2 aspect-[4/3]' : ''}`} />
              ))}
            </div>
          )}
          {m.text && <p className="whitespace-pre-wrap px-3 py-2 text-[14px] leading-snug">{m.text}</p>}
        </div>
      </div>
    )
  }
  return (
    <div className="flex items-end gap-3">
      <AntoniaAvatar size={29} />
      <div data-testid="chat-assistant-msg" className="min-w-0 max-w-[85%] space-y-3">
        {m.text && <div className="whitespace-pre-wrap rounded-card rounded-bl-md border border-line bg-field px-5 py-4 text-[14px] leading-relaxed">{m.text}</div>}
        {m.actions?.map((a, i) => (
          <ActionCard key={i} a={a} onNavigate={onNavigate} />
        ))}
      </div>
    </div>
  )
})

function Typing() {
  return (
    <div data-testid="chat-typing" className="flex items-end gap-3" aria-live="polite">
      <AntoniaAvatar size={29} />
      <div className="flex gap-1.5 rounded-card rounded-bl-md border border-line bg-field px-5 py-5">
        {[0, 1, 2].map((i) => (
          <span key={i} className="h-2.5 w-2.5 rounded-full bg-muted" style={{ animation: `dot 1.2s ${i * 0.2}s infinite` }} />
        ))}
      </div>
    </div>
  )
}

export function ChatList({ onNavigate, scrollRef }: { onNavigate: () => void; scrollRef?: RefObject<HTMLElement | null> }) {
  const { t } = useTranslation()
  const q = useChatMessages()
  const { pending, sending } = useAppUi()
  const count = (q.data?.length ?? 0) + (pending ? 1 : 0)
  const ready = !q.isLoading
  const settled = useRef(false)
  useEffect(() => {
    if (!ready) return
    // jump on first open, glide only for new messages
    const behavior: ScrollBehavior = settled.current ? 'smooth' : 'auto'
    settled.current = true
    const el = scrollRef?.current
    if (el) el.scrollTo({ top: el.scrollHeight, behavior })
    else window.scrollTo({ top: document.documentElement.scrollHeight, behavior })
  }, [count, sending, ready, scrollRef])
  const pendingMsg = useMemo<ChatMessage | null>(() => (pending ? { id: -1, role: 'user', text: pending.text, image_url: pending.imageUrls[0] ?? null, image_urls: pending.imageUrls, actions: [], created_at: '' } : null), [pending])

  if (q.isLoading)
    return (
      <div className="space-y-4">
        <Skeleton className="ml-auto h-16 w-2/3" />
        <Skeleton className="h-24 w-3/4" />
      </div>
    )
  const msgs = q.data ?? []
  return (
    <div className="space-y-5">
      {msgs.length === 0 && !pending && (
        <div className="flex items-end gap-3">
          <AntoniaAvatar size={29} />
          <div className="rounded-card rounded-bl-md border border-line bg-field px-5 py-4 text-[14px] leading-relaxed">{t('chat.empty')}</div>
        </div>
      )}
      {msgs.map((m) => (
        <Bubble key={m.id} m={m} onNavigate={onNavigate} />
      ))}
      {pendingMsg && <Bubble m={pendingMsg} onNavigate={onNavigate} />}
      {sending && <Typing />}
    </div>
  )
}

export function ClearButton() {
  const { t } = useTranslation()
  const clear = useClearChat()
  const fb = useFeedback()
  return (
    <button
      data-testid="chat-clear"
      aria-label={t('chat.clear')}
      className="flex h-10 w-10 items-center justify-center rounded-full text-muted transition-colors active:text-workout"
      onClick={async () => {
        if (await fb.confirm(t('chat.clearConfirm'), { danger: true, okLabel: t('common.delete') })) {
          clear.mutate(undefined, { onSuccess: () => fb.ok(t('chat.cleared')), onError: fb.error })
        }
      }}
    >
      <Trash2 size={18} />
    </button>
  )
}

export function AntoniaSheet() {
  const { sheetOpen, closeAntonia } = useAppUi()
  useOverlay(sheetOpen, closeAntonia)
  if (!sheetOpen) return null
  return <AntoniaSheetView onClose={closeAntonia} />
}

function AntoniaSheetView({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const { sheetRef, overlayRef, bodyRef, handleProps } = useDragToClose(onClose)
  const navigate = useNavigate()
  const { attachments } = useAppUi()
  return (
    <div data-testid="antonia-sheet" className="fixed inset-0 z-[50] flex items-end justify-center lg:pb-3 lg:pl-64" role="dialog" aria-modal="true" aria-label="Antonia AI">
      <div ref={overlayRef} className="anim-fade absolute inset-0 bg-overlay" onClick={onClose} />
      <div ref={sheetRef} className="anim-sheet relative flex w-full max-w-[365px] flex-col rounded-t-[28px] border border-b-0 border-line bg-card lg:h-[min(780px,calc(100dvh-24px))]! lg:max-w-[816px] lg:rounded-[28px] lg:border-b" style={{ height: 'calc(100dvh - env(safe-area-inset-top) - 64px)' }}>
        <div data-testid="antonia-handle" className="shrink-0 touch-none select-none" {...handleProps}>
          <div className="flex justify-center py-3">
            <div className="h-1 w-10 rounded-full bg-fg/20" />
          </div>
          <div className="flex items-center gap-2 px-5 pb-3">
            <AntoniaAvatar size={42} />
            <h2 className="font-display flex-1 text-[24px] font-semibold leading-tight">{t('chat.title')}</h2>
            <ClearButton />
            <button data-testid="antonia-expand" aria-label={t('chat.expand')} onClick={() => closeOverlaysThen(() => navigate('/chat'))} className="flex h-10 w-10 items-center justify-center rounded-full text-muted transition-colors active:text-fg">
              <Maximize2 size={18} />
            </button>
            <button data-testid="antonia-collapse" aria-label={t('chat.collapse')} onClick={onClose} className="flex h-10 w-10 items-center justify-center rounded-full border border-line2 transition-colors active:bg-card2">
              <ChevronDown size={18} />
            </button>
          </div>
        </div>
        <div data-testid="antonia-body" ref={bodyRef} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 pt-2" style={{ paddingBottom: attachments.length ? 180 : 110 }}>
          <ChatList onNavigate={onClose} scrollRef={bodyRef} />
        </div>
      </div>
    </div>
  )
}
