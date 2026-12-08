import { useCallback, useEffect, useMemo, useRef } from 'react'

const CLOSE_DISTANCE = 120 // px
const CLOSE_VELOCITY = 0.5 // px/ms

/**
 * Drag-to-dismiss for bottom sheets.
 * - Spread `handleProps` on the handle/header: dragging there always moves the sheet.
 * - Put `bodyRef` on the scrollable content: a downward pull starting at scrollTop 0 moves the sheet too.
 * The sheet follows the finger via direct style writes (no React renders while dragging).
 */
export function useDragToClose(onClose: () => void) {
  const sheetRef = useRef<HTMLDivElement>(null)
  const overlayRef = useRef<HTMLDivElement>(null)
  const bodyRef = useRef<HTMLDivElement>(null)
  const closeRef = useRef(onClose)
  useEffect(() => {
    closeRef.current = onClose
  })
  const st = useRef({ active: false, y: 0, samples: [] as [number, number][], timers: [] as number[] })

  const begin = useCallback(() => {
    const s = st.current
    s.active = true
    s.samples = []
    s.timers.forEach(window.clearTimeout)
    s.timers = []
    if (sheetRef.current) {
      sheetRef.current.style.animation = 'none'
      sheetRef.current.style.transition = 'none'
    }
    if (overlayRef.current) overlayRef.current.style.transition = 'none'
  }, [])

  const update = useCallback((raw: number) => {
    const s = st.current
    const y = Math.max(0, raw)
    s.y = y
    const now = performance.now()
    s.samples.push([y, now])
    while (s.samples.length > 2 && now - s.samples[0][1] > 120) s.samples.shift()
    if (sheetRef.current) {
      sheetRef.current.style.transform = `translateY(${y}px)`
      if (overlayRef.current) overlayRef.current.style.opacity = String(Math.max(0, 1 - y / (sheetRef.current.offsetHeight || 600)))
    }
  }, [])

  const finish = useCallback((cancelled: boolean) => {
    const s = st.current
    if (!s.active) return
    s.active = false
    const first = s.samples[0]
    const now = performance.now()
    const v = first && now - first[1] > 0 ? (s.y - first[0]) / (now - first[1]) : 0
    const sheet = sheetRef.current
    const overlay = overlayRef.current
    if (!sheet) return
    if (!cancelled && (s.y > CLOSE_DISTANCE || v > CLOSE_VELOCITY)) {
      sheet.style.transition = 'transform .2s ease-out'
      sheet.style.transform = 'translateY(100%)'
      if (overlay) {
        overlay.style.transition = 'opacity .2s ease-out'
        overlay.style.opacity = '0'
      }
      s.timers.push(
        window.setTimeout(() => closeRef.current(), 180),
        // if the owner kept the sheet open, bring it back
        window.setTimeout(() => {
          sheet.style.transition = 'transform .25s cubic-bezier(0.22, 1, 0.36, 1)'
          sheet.style.transform = ''
          if (overlay) overlay.style.opacity = ''
        }, 400),
      )
    } else {
      sheet.style.transition = 'transform .25s cubic-bezier(0.22, 1, 0.36, 1)'
      sheet.style.transform = ''
      if (overlay) {
        overlay.style.transition = 'opacity .25s'
        overlay.style.opacity = ''
      }
    }
  }, [])

  // pointer drag on the handle / header
  const ptr = useRef<{ id: number | null; startY: number }>({ id: null, startY: 0 })
  const handleProps = useMemo(() => {
    const p = ptr.current
    return {
      onPointerDown: (e: React.PointerEvent<HTMLElement>) => {
        if (e.pointerType === 'mouse' && e.button !== 0) return
        // desktop dialogs are centered, not bottom sheets: no drag to dismiss
        if (window.matchMedia('(min-width: 1024px)').matches) return
        if ((e.target as HTMLElement).closest('button, a, input, select, textarea')) return
        p.id = e.pointerId
        p.startY = e.clientY
        try {
          e.currentTarget.setPointerCapture(e.pointerId)
        } catch {
          /* pointer already gone */
        }
        begin()
      },
      onPointerMove: (e: React.PointerEvent<HTMLElement>) => {
        if (p.id !== e.pointerId) return
        update(e.clientY - p.startY)
      },
      onPointerUp: (e: React.PointerEvent<HTMLElement>) => {
        if (p.id !== e.pointerId) return
        p.id = null
        finish(false)
      },
      onPointerCancel: (e: React.PointerEvent<HTMLElement>) => {
        if (p.id !== e.pointerId) return
        p.id = null
        finish(true)
      },
      onLostPointerCapture: (e: React.PointerEvent<HTMLElement>) => {
        if (p.id !== e.pointerId) return
        p.id = null
        finish(true)
      },
    }
  }, [begin, update, finish])

  // pull-down on the scrollable body, only when it is scrolled to the top
  useEffect(() => {
    const body = bodyRef.current
    if (!body) return
    let mode: 'idle' | 'maybe' | 'drag' | 'ignore' = 'idle'
    let startX = 0
    let startY = 0
    const move = (e: TouchEvent) => {
      const t = e.touches[0]
      if (!t) return
      const dy = t.clientY - startY
      if (mode === 'maybe') {
        const dx = Math.abs(t.clientX - startX)
        if (Math.abs(dy) < 6 && dx < 6) return
        if (dy > 0 && dy > dx && body.scrollTop <= 0) {
          mode = 'drag'
          begin()
        } else {
          mode = 'ignore'
          body.removeEventListener('touchmove', move)
          return
        }
      }
      if (mode === 'drag') {
        e.preventDefault()
        update(dy)
      }
    }
    const start = (e: TouchEvent) => {
      body.removeEventListener('touchmove', move)
      if (e.touches.length !== 1) {
        mode = 'ignore'
        return
      }
      startX = e.touches[0].clientX
      startY = e.touches[0].clientY
      if (body.scrollTop <= 0) {
        mode = 'maybe'
        // non-passive only for gestures that start at the top, so normal scrolling is never blocked
        body.addEventListener('touchmove', move, { passive: false })
      } else mode = 'ignore'
    }
    const end = (e: TouchEvent) => {
      body.removeEventListener('touchmove', move)
      if (mode === 'drag') finish(e.type === 'touchcancel')
      mode = 'idle'
    }
    body.addEventListener('touchstart', start, { passive: true })
    body.addEventListener('touchend', end, { passive: true })
    body.addEventListener('touchcancel', end, { passive: true })
    return () => {
      body.removeEventListener('touchstart', start)
      body.removeEventListener('touchmove', move)
      body.removeEventListener('touchend', end)
      body.removeEventListener('touchcancel', end)
    }
  }, [begin, update, finish])

  useEffect(() => {
    const s = st.current
    return () => s.timers.forEach(window.clearTimeout)
  }, [])

  return { sheetRef, overlayRef, bodyRef, handleProps }
}
