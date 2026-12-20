import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation, useNavigate } from 'react-router'
import { ArrowUp, Camera, Maximize2, Mic, Utensils, X } from 'lucide-react'
import { useAppUi } from './AppUi'
import { useFeedback } from '../lib/feedback'
import { closeOverlaysThen } from '../lib/overlay'

interface SpeechRec {
  lang: string
  interimResults: boolean
  continuous: boolean
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
  onend: (() => void) | null
  onerror: (() => void) | null
  start: () => void
  stop: () => void
}
type SpeechCtor = new () => SpeechRec

function getSpeech(): SpeechCtor | null {
  const w = window as unknown as { SpeechRecognition?: SpeechCtor; webkitSpeechRecognition?: SpeechCtor }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

export function Composer({ date }: { date?: string }) {
  const { t, i18n } = useTranslation()
  const { send, openScanner, sending, attachments, attachImages, removeAttachment, clearAttachments } = useAppUi()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const inputRef = useRef<HTMLInputElement>(null)
  const fb = useFeedback()
  const [text, setText] = useState('')
  const [idx, setIdx] = useState(0)
  const [listening, setListening] = useState(false)
  const rec = useRef<SpeechRec | null>(null)
  const placeholders = t('composer.placeholders', { returnObjects: true }) as unknown as string[]

  useEffect(() => {
    const id = setInterval(() => setIdx((i) => i + 1), 4500)
    return () => clearInterval(id)
  }, [])

  // a freshly attached photo asks for a comment: put the cursor in the input
  const lastAttachedUrl = attachments[attachments.length - 1]?.url
  useEffect(() => {
    if (lastAttachedUrl) inputRef.current?.focus()
  }, [lastAttachedUrl])

  const submit = () => {
    const v = text.trim()
    if ((!v && attachments.length === 0) || sending) return
    const images = attachments.map((a) => a.file)
    setText('')
    clearAttachments()
    void send({ text: v, images, date })
  }

  const toggleMic = () => {
    const Ctor = getSpeech()
    if (!Ctor) return fb.err(t('composer.noSpeech'))
    if (listening) {
      rec.current?.stop()
      return
    }
    const r = new Ctor()
    r.lang = i18n.language === 'en' ? 'en-US' : 'uk-UA'
    r.interimResults = true
    r.continuous = false
    r.onresult = (e) => {
      let s = ''
      for (let i = 0; i < e.results.length; i++) s += e.results[i][0].transcript
      setText(s)
    }
    r.onend = () => setListening(false)
    r.onerror = () => setListening(false)
    rec.current = r
    setListening(true)
    try {
      r.start()
    } catch {
      setListening(false)
    }
  }

  const canSend = text.trim().length > 0 || attachments.length > 0
  const showExpand = pathname !== '/chat'
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-0 z-[54] flex justify-center lg:left-64">
      <form
        className="pointer-events-auto flex w-full max-w-[480px] flex-col gap-2.5 px-4 pt-6 lg:max-w-[1120px] lg:px-10"
        style={{ paddingBottom: 'calc(env(safe-area-inset-bottom) + 14px)', background: 'linear-gradient(to top, var(--bg) 55%, transparent)' }}
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
      >
        {attachments.length > 0 && (
          <div data-testid="composer-attachments" className="flex gap-3 overflow-x-auto px-2 pb-1 pt-2">
            {attachments.map((a) => (
              <div key={a.url} data-testid="composer-attachment" className="relative h-14 w-14 shrink-0">
                <img src={a.url} alt={t('composer.attachment')} className="h-14 w-14 rounded-input border border-line2 bg-field object-cover" />
                <button type="button" data-testid="composer-attachment-remove" aria-label={t('composer.removeAttachment')} onClick={() => removeAttachment(a.url)} className="absolute -right-2 -top-2 flex h-6 w-6 items-center justify-center rounded-full border border-line2 bg-card text-fg">
                  <X size={18} strokeWidth={2.6} />
                </button>
              </div>
            ))}
          </div>
        )}
        <div className="flex items-center gap-3 lg:mx-auto lg:w-full lg:max-w-[720px]">
          <button type="button" data-testid="composer-camera" aria-label={t('composer.camera')} onClick={openScanner} className="flex h-13 w-13 shrink-0 items-center justify-center rounded-full border border-line2 bg-card text-fg/90 transition-transform active:scale-95">
            <Camera size={18} />
          </button>
          <div className="flex h-13 min-w-0 flex-1 items-center gap-3 rounded-full border border-line2 bg-card pl-4 pr-2 transition-[border-color,box-shadow] focus-within:border-sel/70 focus-within:shadow-[0_0_0_3px_color-mix(in_srgb,var(--sel)_14%,transparent)]">
            <Utensils size={18} className="shrink-0 text-muted" aria-hidden />
            <input
              ref={inputRef}
              value={listening && !text ? t('composer.listening') : text}
              onChange={(e) => setText(e.target.value)}
              onPaste={(e) => {
                const files = Array.from(e.clipboardData.files).filter((f) => f.type.startsWith('image/'))
                if (files.length === 0) return
                e.preventDefault()
                void attachImages(files)
              }}
              placeholder={attachments.length > 0 ? t('composer.attachPlaceholder') : placeholders[idx % placeholders.length]}
              data-testid="composer-input"
              aria-label="Antonia"
              enterKeyHint="send"
              className="min-w-0 flex-1 bg-transparent text-[16px] outline-none"
            />
            {showExpand && (
              <button type="button" data-testid="composer-expand" aria-label={t('composer.expand')} onClick={() => closeOverlaysThen(() => navigate('/chat'))} className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-muted transition-colors active:bg-card2 active:text-fg">
                <Maximize2 size={18} />
              </button>
            )}
          </div>
          {canSend ? (
            <button type="submit" data-testid="composer-send" aria-label={t('composer.send')} disabled={sending} className="btn-fab">
              <ArrowUp size={18} strokeWidth={2.4} />
            </button>
          ) : (
            <button type="button" data-testid="composer-mic" aria-label={t('composer.mic')} aria-pressed={listening} onClick={toggleMic} className={`btn-fab ${listening ? 'animate-pulse ring-4 ring-accent/30' : ''}`}>
              <Mic size={18} />
            </button>
          )}
        </div>
      </form>
    </div>
  )
}
