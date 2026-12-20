import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ImagePlus } from 'lucide-react'
import { useAppUi } from './AppUi'

const hasFiles = (e: DragEvent) => Array.from(e.dataTransfer?.types ?? []).includes('Files')

/**
 * Drop image files from the computer anywhere on the page to attach them to the composer.
 * The listeners live on the window: without them the browser opens a dropped file and leaves the app.
 * Where there is no chat (no composer, no sheet) a drop is just ignored.
 */
export function ImageDropZone({ enabled }: { enabled: boolean }) {
  const { t } = useTranslation()
  const { attachImages } = useAppUi()
  const [over, setOver] = useState(false)

  useEffect(() => {
    let depth = 0
    const onEnter = (e: DragEvent) => {
      if (!hasFiles(e)) return
      e.preventDefault()
      depth++
      if (enabled) setOver(true)
    }
    const onOver = (e: DragEvent) => {
      if (!hasFiles(e)) return
      e.preventDefault()
      if (e.dataTransfer) e.dataTransfer.dropEffect = enabled ? 'copy' : 'none'
    }
    const onLeave = (e: DragEvent) => {
      if (!hasFiles(e)) return
      depth = Math.max(0, depth - 1)
      if (depth === 0) setOver(false)
    }
    const onDrop = (e: DragEvent) => {
      if (!hasFiles(e)) return
      e.preventDefault()
      depth = 0
      setOver(false)
      if (enabled) void attachImages(Array.from(e.dataTransfer?.files ?? []))
    }
    window.addEventListener('dragenter', onEnter)
    window.addEventListener('dragover', onOver)
    window.addEventListener('dragleave', onLeave)
    window.addEventListener('drop', onDrop)
    return () => {
      window.removeEventListener('dragenter', onEnter)
      window.removeEventListener('dragover', onOver)
      window.removeEventListener('dragleave', onLeave)
      window.removeEventListener('drop', onDrop)
    }
  }, [enabled, attachImages])

  if (!over || !enabled) return null
  return (
    <div data-testid="drop-zone" className="anim-fade pointer-events-none fixed inset-0 z-[60] flex items-center justify-center bg-overlay p-4" aria-hidden>
      <div className="flex h-full max-h-[420px] w-full max-w-[640px] flex-col items-center justify-center gap-3 rounded-card border-2 border-dashed border-accent bg-card/90 text-accent">
        <ImagePlus size={40} strokeWidth={1.6} />
        <p className="font-display text-[24px] font-medium">{t('composer.dropHere')}</p>
      </div>
    </div>
  )
}
