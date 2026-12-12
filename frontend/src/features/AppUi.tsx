import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useLocation } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { applyChanged, sendChat } from '../api/hooks'
import type { ChatMessage } from '../api/types'
import { useFeedback } from '../lib/feedback'
import { guessMeal, todayISO } from '../lib/date'
import { MAX_PHOTOS, shrinkImage } from '../lib/image'
import { clearStaleOverlayMarker } from '../lib/overlay'

export interface Attachment {
  file: File
  url: string
}
export interface Pending {
  text: string
  imageUrls: string[]
}
interface Ctx {
  sheetOpen: boolean
  openAntonia: () => void
  closeAntonia: () => void
  scannerOpen: boolean
  openScanner: () => void
  closeScanner: () => void
  pending: Pending | null
  sending: boolean
  /** Photos waiting in the composer (at most MAX_PHOTOS); sent together with the next message. */
  attachments: Attachment[]
  /** Shrinks the pictures and adds them to the composer draft; non-images and anything over the limit are ignored with a toast. */
  attachImages: (blobs: Blob[]) => Promise<void>
  removeAttachment: (url: string) => void
  clearAttachments: () => void
  /** Sends a message to Antonia. Optionally opens the bottom sheet. */
  send: (p: { text: string; images?: Blob[]; date?: string; openSheet?: boolean }) => Promise<void>
}
const AppUi = createContext<Ctx>(null as unknown as Ctx)
export const useAppUi = () => useContext(AppUi)

export function AppUiProvider({ children, isChatPage }: { children: ReactNode; isChatPage: boolean }) {
  const qc = useQueryClient()
  const fb = useFeedback()
  const { t } = useTranslation()
  const [sheetOpen, setSheetOpen] = useState(false)
  const [scannerOpen, setScannerOpen] = useState(false)
  const [pending, setPending] = useState<Pending | null>(null)
  const [sending, setSending] = useState(false)
  const [attachments, setAttachments] = useState<Attachment[]>([])
  const attachRef = useRef<Attachment[]>([])
  const busy = useRef(false)
  const { pathname } = useLocation()

  // a leftover overlay history marker (page reloaded while a sheet was open) would need an extra Back press
  useEffect(() => clearStaleOverlayMarker(), [])
  // any route change dismisses the chat sheet and the scanner
  const [seenPath, setSeenPath] = useState(pathname)
  if (seenPath !== pathname) {
    setSeenPath(pathname)
    setSheetOpen(false)
    setScannerOpen(false)
  }

  const setDraft = useCallback((next: Attachment[]) => {
    attachRef.current.filter((a) => !next.includes(a)).forEach((a) => URL.revokeObjectURL(a.url))
    attachRef.current = next
    setAttachments(next)
  }, [])
  // revoke the draft's object URLs when the app shell goes away (logout)
  useEffect(() => () => setDraft([]), [setDraft])

  const attachImages = useCallback(
    async (blobs: Blob[]) => {
      const images = blobs.filter((b) => b.type.startsWith('image/'))
      if (images.length < blobs.length) fb.err(t('composer.onlyImages'))
      const room = MAX_PHOTOS - attachRef.current.length
      if (images.length > room) fb.err(t('composer.tooManyPhotos', { max: MAX_PHOTOS }))
      const files = await Promise.all(images.slice(0, Math.max(room, 0)).map((b) => shrinkImage(b)))
      // re-check: another batch may have landed while resizing
      const next = [...attachRef.current, ...files.map((file) => ({ file, url: URL.createObjectURL(file) }))]
      const extra = next.splice(MAX_PHOTOS)
      extra.forEach((a) => URL.revokeObjectURL(a.url))
      setDraft(next)
    },
    [setDraft, fb, t],
  )
  const removeAttachment = useCallback((url: string) => setDraft(attachRef.current.filter((a) => a.url !== url)), [setDraft])
  const clearAttachments = useCallback(() => setDraft([]), [setDraft])

  const openAntonia = useCallback(() => setSheetOpen(true), [])
  const closeAntonia = useCallback(() => setSheetOpen(false), [])
  const openScanner = useCallback(() => setScannerOpen(true), [])
  const closeScanner = useCallback(() => setScannerOpen(false), [])

  const send: Ctx['send'] = useCallback(
    async ({ text, images = [], date, openSheet = true }) => {
      if (busy.current) return
      if (!text.trim() && images.length === 0) return
      if (openSheet && !isChatPage) setSheetOpen(true)
      busy.current = true
      setSending(true)
      const files = await Promise.all(images.map((i) => (i instanceof File ? i : shrinkImage(i))))
      const urls = files.map((f) => URL.createObjectURL(f))
      setPending({ text, imageUrls: urls })
      try {
        const res = await sendChat({ text, images: files, date: date ?? todayISO(), meal: guessMeal() })
        qc.setQueryData<ChatMessage[]>(['chat'], (old) => {
          const base = old ?? []
          const ids = new Set(base.map((m) => m.id))
          return [...base, ...res.messages.filter((m) => !ids.has(m.id))]
        })
        applyChanged(qc, res.changed ?? [])
      } catch (e) {
        fb.error(e)
        void qc.invalidateQueries({ queryKey: ['chat'] })
        if (!(e instanceof Error) || !e.message) fb.err(t('chat.failed'))
      } finally {
        setPending(null)
        setSending(false)
        busy.current = false
        if (urls.length) setTimeout(() => urls.forEach((u) => URL.revokeObjectURL(u)), 60_000)
      }
    },
    [qc, fb, isChatPage, t],
  )

  const value = useMemo<Ctx>(
    () => ({
      sheetOpen,
      openAntonia,
      closeAntonia,
      scannerOpen,
      openScanner,
      closeScanner,
      pending,
      sending,
      attachments,
      attachImages,
      removeAttachment,
      clearAttachments,
      send,
    }),
    [sheetOpen, scannerOpen, pending, sending, attachments, attachImages, removeAttachment, clearAttachments, send, openAntonia, closeAntonia, openScanner, closeScanner],
  )
  return <AppUi.Provider value={value}>{children}</AppUi.Provider>
}
