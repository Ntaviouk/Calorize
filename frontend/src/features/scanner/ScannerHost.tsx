import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { BrowserMultiFormatReader } from '@zxing/browser'
import { BarcodeFormat, DecodeHintType } from '@zxing/library'
import { Image as ImageIcon, Lightbulb, LightbulbOff, X } from 'lucide-react'
import { fetchBarcode, useProductFromPhoto } from '../../api/hooks'
import { ApiError } from '../../api/client'
import type { BarcodeHint, Product } from '../../api/types'
import { Spinner } from '../../components/ui'
import { useAppUi } from '../AppUi'
import { useFeedback } from '../../lib/feedback'
import { shrinkImage } from '../../lib/image'
import { useOverlay } from '../../lib/overlay'
import { ProductFormModal, ProductSheet } from '../products/ProductForms'

interface Props {
  date: string
}

export function ScannerHost({ date }: Props) {
  const { scannerOpen, closeScanner, attachImages } = useAppUi()
  const { t } = useTranslation()
  const fb = useFeedback()
  const fromPhoto = useProductFromPhoto()
  const [product, setProduct] = useState<Product | null>(null)
  const [missing, setMissing] = useState<string | null>(null)
  const [creating, setCreating] = useState<string | null>(null)
  const [looking, setLooking] = useState(false)
  const [slow, setSlow] = useState(false) // after a few seconds the backend is probably searching the web
  const [hint, setHint] = useState<BarcodeHint | null>(null)
  const labelInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!looking) return
    const id = window.setTimeout(() => setSlow(true), 3000)
    return () => {
      window.clearTimeout(id)
      setSlow(false)
    }
  }, [looking])

  const onCode = useCallback(
    async (code: string) => {
      setLooking(true)
      setHint(null)
      try {
        const p = await fetchBarcode(code)
        closeScanner()
        setProduct(p)
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) {
          const h = (e.body as { hint?: BarcodeHint | null } | undefined)?.hint
          setHint(h ?? null)
          setMissing(code)
        } else if (e instanceof DOMException && (e.name === 'TimeoutError' || e.name === 'AbortError')) {
          setMissing(code)
        } else fb.error(e)
      } finally {
        setLooking(false)
      }
    },
    [closeScanner, fb],
  )

  const dismiss = useCallback(() => {
    setMissing(null)
    closeScanner()
  }, [closeScanner])

  const onPhoto = useCallback(
    (blobs: Blob[]) => {
      closeScanner()
      void attachImages(blobs)
    },
    [closeScanner, attachImages],
  )

  return (
    <>
      {scannerOpen && <Scanner onCode={onCode} onPhoto={onPhoto} onClose={dismiss} busy={looking || missing !== null} status={looking ? (slow ? t('scan.lookingWeb') : t('scan.looking')) : null} />}
      {scannerOpen && missing && (
        <div className="anim-fade fixed inset-0 z-[90] flex items-end justify-center bg-overlay p-4 lg:items-center">
          <div data-testid="scan-missing" className="anim-sheet mb-4 w-full max-w-[460px] lg:mb-0 rounded-card border border-line2 bg-card p-6">
            <p className="font-display mb-1 text-[24px] font-semibold leading-tight">{t('scan.notFound', { code: missing })}</p>
            {hint?.title && <p className="mb-5 text-muted">{[hint.title, hint.brand].filter(Boolean).join(' · ')}</p>}
            {!hint?.title && <div className="mb-4" />}
            {fromPhoto.isPending ? (
              <p className="flex items-center gap-3 text-muted">
                <Spinner /> {t('scan.reading')}
              </p>
            ) : (
              <div className="space-y-3">
                <button data-testid="scan-photo-label" className="btn-primary w-full" onClick={() => labelInput.current?.click()}>
                  {t('scan.photoLabel')}
                </button>
                <button
                  data-testid="scan-create-manual"
                  className="btn-ghost w-full"
                  onClick={() => {
                    setCreating(missing)
                    setMissing(null)
                    closeScanner()
                  }}
                >
                  {t('scan.createManual')}
                </button>
                <button data-testid="scan-cancel" className="w-full py-2 font-semibold text-muted" onClick={() => setMissing(null)}>
                  {t('common.cancel')}
                </button>
              </div>
            )}
            <input
              data-testid="scan-label-input"
              ref={labelInput}
              type="file"
              accept="image/*"
              capture="environment"
              hidden
              onChange={async (e) => {
                const f = e.target.files?.[0]
                e.target.value = ''
                if (!f) return
                const img = await shrinkImage(f)
                fromPhoto.mutate(
                  { image: img, barcode: missing, hint: hint?.title ? [hint.title, hint.brand].filter(Boolean).join(', ') : undefined },
                  {
                    onSuccess: (p) => {
                      setMissing(null)
                      closeScanner()
                      setProduct(p)
                    },
                    onError: fb.error,
                  },
                )
              }}
            />
          </div>
        </div>
      )}
      {creating && <ProductFormModal open barcode={creating} prefill={hint} onClose={() => setCreating(null)} onSaved={(p) => setProduct(p)} />}
      {product && <ProductSheet product={product} date={date} onClose={() => setProduct(null)} />}
    </>
  )
}

function Scanner({ onCode, onPhoto, onClose, busy, status }: { onCode: (c: string) => void; onPhoto: (b: Blob[]) => void; onClose: () => void; busy: boolean; status: string | null }) {
  const { t } = useTranslation()
  const video = useRef<HTMLVideoElement>(null)
  const gallery = useRef<HTMLInputElement>(null)
  const [camErr, setCamErr] = useState(false)
  const [torch, setTorch] = useState<boolean | null>(null) // null = unsupported
  const track = useRef<MediaStreamTrack | null>(null)
  const last = useRef({ code: '', at: 0 })
  const busyRef = useRef(busy)
  busyRef.current = busy

  useOverlay(true, onClose)

  useEffect(() => {
    let stop: (() => void) | null = null
    let cancelled = false
    const hints = new Map()
    hints.set(DecodeHintType.POSSIBLE_FORMATS, [BarcodeFormat.EAN_13, BarcodeFormat.EAN_8, BarcodeFormat.UPC_A, BarcodeFormat.UPC_E, BarcodeFormat.CODE_128, BarcodeFormat.CODE_39, BarcodeFormat.QR_CODE])
    const reader = new BrowserMultiFormatReader(hints, { delayBetweenScanAttempts: 200 })
    if (!navigator.mediaDevices?.getUserMedia) {
      setCamErr(true)
      return
    }
    reader
      .decodeFromConstraints({ video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } } }, video.current!, (result) => {
        if (!result || busyRef.current) return
        const code = result.getText()
        const now = Date.now()
        if (last.current.code === code && now - last.current.at < 3000) return
        last.current = { code, at: now }
        navigator.vibrate?.(40)
        onCode(code)
      })
      .then((controls) => {
        if (cancelled) return controls.stop()
        stop = () => controls.stop()
        const stream = video.current?.srcObject as MediaStream | null
        const tr = stream?.getVideoTracks()[0] ?? null
        track.current = tr
        const caps = (tr?.getCapabilities?.() ?? {}) as { torch?: boolean }
        if (caps.torch) setTorch(false)
      })
      .catch(() => setCamErr(true))
    return () => {
      cancelled = true
      stop?.()
      track.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const toggleTorch = async () => {
    const next = !torch
    try {
      await track.current?.applyConstraints({ advanced: [{ torch: next } as MediaTrackConstraintSet] })
      setTorch(next)
    } catch {
      /* unsupported */
    }
  }

  const shutter = () => {
    const v = video.current
    if (!v || !v.videoWidth) return gallery.current?.click()
    const c = document.createElement('canvas')
    c.width = v.videoWidth
    c.height = v.videoHeight
    c.getContext('2d')!.drawImage(v, 0, 0)
    c.toBlob((b) => b && onPhoto([b]), 'image/jpeg', 0.9)
  }

  const fromGallery = async (f: File) => {
    // Try to read a barcode from the picture first, otherwise treat it as a food photo.
    try {
      const url = URL.createObjectURL(f)
      const r = await new BrowserMultiFormatReader().decodeFromImageUrl(url)
      URL.revokeObjectURL(url)
      if (r) return onCode(r.getText())
    } catch {
      /* no barcode */
    }
    onPhoto([f])
  }

  return (
    <div data-testid="scanner" className="anim-fade fixed inset-0 z-[80] bg-black text-white" role="dialog" aria-modal="true" aria-label={t('scan.hint')}>
      <video ref={video} className="absolute inset-0 h-full w-full object-cover" playsInline muted autoPlay />
      <div className="absolute inset-0 bg-black/30" />
      <div className="absolute inset-x-0 top-0 flex items-start justify-between px-5" style={{ paddingTop: 'calc(env(safe-area-inset-top) + 16px)' }}>
        <button data-testid="scanner-close" aria-label={t('scan.close')} onClick={onClose} className="flex h-11 w-11 items-center justify-center">
          <X size={30} />
        </button>
        <p className="max-w-[60%] pt-1 text-center text-[17px] leading-snug text-white/90">{camErr ? t('scan.noCamera') : t('scan.hint')}</p>
        {torch !== null ? (
          <button aria-label={t('scan.torch')} aria-pressed={torch} onClick={toggleTorch} className="flex h-11 w-11 items-center justify-center">
            {torch ? <Lightbulb size={28} className="text-sel" /> : <LightbulbOff size={28} />}
          </button>
        ) : (
          <span className="w-11" />
        )}
      </div>
      <div className="absolute left-1/2 top-1/2 h-[220px] w-[min(86vw,420px)] -translate-x-1/2 -translate-y-1/2">
        <div className="absolute inset-0 rounded-[22px] border border-white/40" />
        {[
          'left-0 top-0 rounded-tl-[22px] border-l-[3px] border-t-[3px]',
          'right-0 top-0 rounded-tr-[22px] border-r-[3px] border-t-[3px]',
          'bottom-0 left-0 rounded-bl-[22px] border-b-[3px] border-l-[3px]',
          'bottom-0 right-0 rounded-br-[22px] border-b-[3px] border-r-[3px]',
        ].map((c) => (
          <span key={c} className={`absolute h-[30px] w-[30px] border-sel ${c}`} />
        ))}
        <span className="absolute left-3 right-3 h-[2px] rounded-full bg-sel/80" style={{ animation: 'scan 2.4s ease-in-out infinite' }} />
        {busy && (
          <div data-testid="scanner-busy" className="absolute inset-0 flex flex-col items-center justify-center gap-3 rounded-[22px] bg-black/55" role="status" aria-live="polite">
            <Spinner size={30} />
            {status && <p className="px-4 text-center text-[16px] font-semibold">{status}</p>}
          </div>
        )}
      </div>
      <div className="absolute inset-x-0 bottom-0 flex items-center justify-center" style={{ paddingBottom: 'calc(env(safe-area-inset-bottom) + 40px)' }}>
        <button data-testid="scanner-gallery" aria-label={t('scan.gallery')} onClick={() => gallery.current?.click()} className="absolute left-12 flex h-12 w-12 items-center justify-center">
          <ImageIcon size={32} />
        </button>
        <button data-testid="scanner-shutter" aria-label={t('scan.shutter')} onClick={shutter} className="h-[84px] w-[84px] rounded-full border-[5px] border-white/70 bg-white transition-transform active:scale-95" />
        <input
          data-testid="scanner-gallery-input"
          ref={gallery}
          type="file"
          accept="image/*"
          multiple
          hidden
          onChange={(e) => {
            const files = Array.from(e.target.files ?? [])
            e.target.value = ''
            if (files.length === 1) void fromGallery(files[0])
            else if (files.length > 1) onPhoto(files)
          }}
        />
      </div>
    </div>
  )
}
