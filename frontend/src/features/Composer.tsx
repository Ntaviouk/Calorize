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
    <div className="pointer-events-none fixed inset-x-0 bottom-0 z-[58] flex justify-center">
      <form
        className="pointer-events-auto flex w-full max-w-[480px] items-center gap-3 px-3.5 pt-6"
        style={{ paddingBottom: 'calc(env(safe-area-inset-bottom) + 14px)', background: 'linear-gradient(to top, var(--bg) 55%, transparent)' }}
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
      >
        <button type="button" aria-label={t('composer.camera')} onClick={openScanner} className="flex h-[52px] w-[52px] shrink-0 items-center justify-center rounded-full border border-line bg-card active:scale-95">
          <Camera size={22} />
        </button>
        <div className="flex h-[52px] min-w-0 flex-1 items-center gap-3 rounded-full border border-accent-d/70 bg-card px-4 shadow-[0_0_22px_rgba(245,158,11,0.12)] transition-[border-color,box-shadow] focus-within:border-accent focus-within:shadow-[0_0_26px_rgba(245,158,11,0.22)]">
          <Utensils size={20} className="shrink-0 text-accent" aria-hidden />
          <input
            value={listening && !text ? t('composer.listening') : text}
            onChange={(e) => setText(e.target.value)}
            placeholder={placeholders[idx % placeholders.length]}
            aria-label="Mira"
            enterKeyHint="send"
            className="min-w-0 flex-1 bg-transparent text-[17px] outline-none"
          />
        </div>
        {hasText ? (
          <button type="submit" aria-label={t('composer.send')} disabled={sending} className="flex h-[52px] w-[52px] shrink-0 items-center justify-center rounded-full bg-accent text-black active:scale-95 disabled:opacity-60">
            <ArrowUp size={24} strokeWidth={2.6} />
          </button>
        ) : (
          <button type="button" aria-label={t('composer.mic')} aria-pressed={listening} onClick={toggleMic} className={`flex h-[52px] w-[52px] shrink-0 items-center justify-center rounded-full bg-accent text-black active:scale-95 ${listening ? 'animate-pulse ring-4 ring-accent/40' : ''}`}>
            <Mic size={24} />
          </button>
        )}
      </form>
    </div>
  )
}
