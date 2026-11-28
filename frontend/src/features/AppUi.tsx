import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useLocation } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { applyChanged, sendChat } from '../api/hooks'
import type { ChatMessage } from '../api/types'
import { useFeedback } from '../lib/feedback'
import { guessMeal, todayISO } from '../lib/date'
import { shrinkImage } from '../lib/image'
import { clearStaleOverlayMarker } from '../lib/overlay'

export interface Attachment {
  file: File
  url: string
}
export interface Pending {
  text: string
  imageUrl: string | null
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
  /** Photo waiting in the composer; sent together with the next message. */
  attachment: Attachment | null
  /** Shrinks the picture and keeps it as the composer draft (replaces any earlier one). */
  attachImage: (blob: Blob) => Promise<void>
  clearAttachment: () => void
  /** Sends a message to Antonia. Optionally opens the bottom sheet. */
  send: (p: { text: string; image?: Blob | null; date?: string; openSheet?: boolean }) => Promise<void>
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
  const [attachment, setAttachment] = useState<Attachment | null>(null)
  const attachUrl = useRef<string | null>(null)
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

  const setDraftUrl = useCallback((url: string | null) => {
    if (attachUrl.current) URL.revokeObjectURL(attachUrl.current)
    attachUrl.current = url
  }, [])
  // revoke the draft's object URL when the app shell goes away (logout)
  useEffect(() => () => setDraftUrl(null), [setDraftUrl])

  const attachImage = useCallback(
    async (blob: Blob) => {
      const file = await shrinkImage(blob)
      const url = URL.createObjectURL(file)
      setDraftUrl(url)
      setAttachment({ file, url })
    },
    [setDraftUrl],
  )
  const clearAttachment = useCallback(() => {
    setDraftUrl(null)
    setAttachment(null)
  }, [setDraftUrl])

  const openAntonia = useCallback(() => setSheetOpen(true), [])
  const closeAntonia = useCallback(() => setSheetOpen(false), [])
  const openScanner = useCallback(() => setScannerOpen(true), [])
  const closeScanner = useCallback(() => setScannerOpen(false), [])

  const send: Ctx['send'] = useCallback(
    async ({ text, image, date, openSheet = true }) => {
      if (busy.current) return
      if (!text.trim() && !image) return
      if (openSheet && !isChatPage) setSheetOpen(true)
      busy.current = true
      setSending(true)
      let url: string | null = null
      let file: File | null = null
      if (image) {
        file = image instanceof File ? image : await shrinkImage(image)
        url = URL.createObjectURL(file)
      }
      setPending({ text, imageUrl: url })
      try {
        const res = await sendChat({ text, image: file, date: date ?? todayISO(), meal: guessMeal() })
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
        if (url) setTimeout(() => URL.revokeObjectURL(url!), 60_000)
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
      attachment,
      attachImage,
      clearAttachment,
      send,
    }),
    [sheetOpen, scannerOpen, pending, sending, attachment, attachImage, clearAttachment, send, openAntonia, closeAntonia, openScanner, closeScanner],
  )
  return <AppUi.Provider value={value}>{children}</AppUi.Provider>
}
