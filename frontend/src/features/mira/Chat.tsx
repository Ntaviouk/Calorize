import { useEffect, useRef } from 'react'
import { useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { Check, ChevronDown, ChevronRight, Trash2 } from 'lucide-react'
import { useChatMessages, useClearChat } from '../../api/hooks'
import type { ChatAction, ChatMessage } from '../../api/types'
import { useAppUi } from '../AppUi'
import { useFeedback } from '../../lib/feedback'
import { Skeleton } from '../../components/ui'

export function MiraAvatar({ size = 40 }: { size?: number }) {
  return (
    <div className="flex shrink-0 items-center justify-center rounded-full font-bold" style={{ width: size, height: size, fontSize: size * 0.36, background: 'linear-gradient(135deg,#4b4540,#2a2724)' }} aria-hidden>
      MI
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
      <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-ok text-white">
        <Check size={19} strokeWidth={3} />
      </span>
      <span className="min-w-0 flex-1 text-left">
        <span className="block truncate text-[13.5px] font-bold text-[#d1fae5]" style={{ color: 'var(--action-title, #d1fae5)' }}>
          {title}
        </span>
        {canShow && <span className="block text-[12px] text-[#9dd9c0]">{t('chat.showInDiary')}</span>}
      </span>
      {canShow && <ChevronRight size={16} className="text-[#9dd9c0]" />}
    </>
  )
  const cls = 'flex w-full items-center gap-4 rounded-[26px] border border-ok/30 bg-[#12352a] px-4 py-3'
  if (!canShow) return <div className={cls}>{body}</div>
  return (
    <button
      className={cls}
      onClick={() => {
        onNavigate()
        navigate(`/?d=${a.date}${a.meal ? `&meal=${a.meal}` : ''}`)
      }}
    >
      {body}
    </button>
  )
}

function Bubble({ m, onNavigate }: { m: ChatMessage; onNavigate: () => void }) {
  if (m.role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[82%] rounded-[26px] bg-card2 p-2">
          {m.image_url && <img src={m.image_url} alt="" className="mb-1 max-h-[258.5px] w-full rounded-[20px] object-cover" />}
          {m.text && <p className="whitespace-pre-wrap px-3 py-2 text-[13px] leading-snug">{m.text}</p>}
        </div>
      </div>
    )
  }
  return (
    <div className="flex items-end gap-3">
      <MiraAvatar size={29} />
      <div className="min-w-0 max-w-[85%] space-y-3">
        {m.text && <div className="whitespace-pre-wrap rounded-[26px] bg-field px-5 py-4 text-[13px] leading-relaxed">{m.text}</div>}
        {m.actions?.map((a, i) => (
          <ActionCard key={i} a={a} onNavigate={onNavigate} />
        ))}
      </div>
    </div>
  )
}

function Typing() {
  return (
    <div className="flex items-end gap-3" aria-live="polite">
      <MiraAvatar size={29} />
      <div className="flex gap-1.5 rounded-[26px] bg-field px-5 py-5">
        {[0, 1, 2].map((i) => (
          <span key={i} className="h-2.5 w-2.5 rounded-full bg-muted" style={{ animation: `dot 1.2s ${i * 0.2}s infinite` }} />
        ))}
      </div>
    </div>
  )
}

export function ChatList({ onNavigate }: { onNavigate: () => void }) {
  const { t } = useTranslation()
  const q = useChatMessages()
  const { pending, sending } = useAppUi()
  const end = useRef<HTMLDivElement>(null)
  const count = (q.data?.length ?? 0) + (pending ? 1 : 0)
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [count, sending])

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
          <MiraAvatar size={29} />
          <div className="rounded-[26px] bg-field px-5 py-4 text-[13px] leading-relaxed">{t('chat.empty')}</div>
        </div>
      )}
      {msgs.map((m) => (
        <Bubble key={m.id} m={m} onNavigate={onNavigate} />
      ))}
      {pending && (
        <Bubble m={{ id: -1, role: 'user', text: pending.text, image_url: pending.imageUrl, actions: [], created_at: '' }} onNavigate={onNavigate} />
      )}
      {sending && <Typing />}
      <div ref={end} />
    </div>
  )
}

export function ClearButton() {
  const { t } = useTranslation()
  const clear = useClearChat()
  const fb = useFeedback()
  return (
    <button
      aria-label={t('chat.clear')}
      className="flex h-10 w-10 items-center justify-center rounded-full text-muted"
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

export function MiraSheet() {
  const { t } = useTranslation()
  const { sheetOpen, closeMira } = useAppUi()
  if (!sheetOpen) return null
  return (
    <div className="fixed inset-0 z-[50] flex items-end justify-center" role="dialog" aria-label="Mira AI">
      <div className="anim-fade absolute inset-0 bg-black/50" onClick={closeMira} />
      <div className="anim-sheet relative flex w-full max-w-[365px] flex-col rounded-t-[36px] border border-b-0 border-line bg-card" style={{ height: 'calc(100dvh - env(safe-area-inset-top) - 64px)' }}>
        <div className="flex justify-center py-3">
          <div className="h-1.5 w-14 rounded-full bg-muted/50" />
        </div>
        <div className="flex items-center gap-3 px-5 pb-3">
          <MiraAvatar size={42} />
          <h2 className="flex-1 text-[16.5px] font-bold">{t('chat.title')}</h2>
          <ClearButton />
          <button onClick={closeMira} className="flex h-12 items-center gap-2 rounded-full border border-line px-4 text-[13px] font-semibold">
            <ChevronDown size={14} />
            {t('chat.collapse')}
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-[110px] pt-2">
          <ChatList onNavigate={closeMira} />
        </div>
      </div>
    </div>
  )
}
