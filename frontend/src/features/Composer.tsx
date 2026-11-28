import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ArrowUp, Camera, Mic, Utensils } from 'lucide-react'
import { useAppUi } from './AppUi'
import { useFeedback } from '../lib/feedback'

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
  const { send, openScanner, sending } = useAppUi()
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

  const submit = () => {
    const v = text.trim()
    if (!v || sending) return
    setText('')
    void send({ text: v, date })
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

  const hasText = text.trim().length > 0
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-0 z-[54] flex justify-center">
      <form
        className="pointer-events-auto flex w-full max-w-[480px] items-center gap-3 px-3.5 pt-6"
        style={{ paddingBottom: 'calc(env(safe-area-inset-bottom) + 14px)', background: 'linear-gradient(to top, var(--bg) 55%, transparent)' }}
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
      >
        <button type="button" data-testid="composer-camera" aria-label={t('composer.camera')} onClick={openScanner} className="flex h-[52px] w-[52px] shrink-0 items-center justify-center rounded-full border border-line2 bg-card text-fg/90 transition-transform active:scale-95">
          <Camera size={21} />
        </button>
        <div className="flex h-[52px] min-w-0 flex-1 items-center gap-3 rounded-full border border-line2 bg-card px-4 transition-[border-color,box-shadow] focus-within:border-sel/70 focus-within:shadow-[0_0_0_3px_color-mix(in_srgb,var(--sel)_14%,transparent)]">
          <Utensils size={19} className="shrink-0 text-sel" aria-hidden />
          <input
            value={listening && !text ? t('composer.listening') : text}
            onChange={(e) => setText(e.target.value)}
            placeholder={placeholders[idx % placeholders.length]}
            data-testid="composer-input"
            aria-label="Antonia"
            enterKeyHint="send"
            className="min-w-0 flex-1 bg-transparent text-[16px] outline-none"
          />
        </div>
        {hasText ? (
          <button type="submit" data-testid="composer-send" aria-label={t('composer.send')} disabled={sending} className="btn-fab">
            <ArrowUp size={22} strokeWidth={2.4} />
          </button>
        ) : (
          <button type="button" data-testid="composer-mic" aria-label={t('composer.mic')} aria-pressed={listening} onClick={toggleMic} className={`btn-fab ${listening ? 'animate-pulse ring-4 ring-sel/30' : ''}`}>
            <Mic size={22} />
          </button>
        )}
      </form>
    </div>
  )
}
