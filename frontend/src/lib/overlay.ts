import { useEffect, useRef } from 'react'

/* ---------- ref-counted body scroll lock ---------- */
let locks = 0
let saved = ''

/** Locks page scroll. Returns an idempotent unlock function. The body is restored only when the last lock is released. */
export function lockScroll(): () => void {
  if (locks++ === 0) {
    saved = document.body.style.overflow
    document.body.style.overflow = 'hidden'
  }
  let done = false
  return () => {
    if (done) return
    done = true
    if (--locks === 0) document.body.style.overflow = saved
  }
}

export function useLockScroll(active: boolean) {
  useEffect(() => (active ? lockScroll() : undefined), [active])
}

/* ---------- back button / Escape handling for stacked overlays ---------- */
// Every open overlay pushes one history entry tagged with its depth, so the browser Back button, the iOS edge
// swipe and the Android back gesture close the topmost overlay instead of leaving the page.
interface Entry {
  depth: number
  close: () => void
  timer?: number
  popped?: boolean // history already moved past this entry, so don't call history.back() for it
}
const stack: Entry[] = []
let listening = false

const depthOf = (s: unknown): number => {
  const v = (s as { __ov?: unknown } | null)?.__ov
  return typeof v === 'number' ? v : 0
}

function onPop() {
  const d = depthOf(window.history.state)
  for (let i = stack.length - 1; i >= 0; i--) {
    if (stack[i].depth > d) {
      const [e] = stack.splice(i, 1)
      e.close()
    }
  }
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape' && stack.length) stack[stack.length - 1].close()
}

function ensureListeners() {
  if (listening) return
  listening = true
  window.addEventListener('popstate', onPop)
  window.addEventListener('keydown', onKey)
}

/** Closes the topmost overlay (as the Back button would). Returns false when nothing is open. */
export function closeTopOverlay(): boolean {
  const top = stack[stack.length - 1]
  if (!top) return false
  top.close()
  return true
}

/** Closes every open overlay, drops their history entries, then runs `fn`. Use before navigating from inside/over an overlay. */
export function closeOverlaysThen(fn: () => void) {
  const d = depthOf(window.history.state)
  if (!stack.length || d === 0) return fn()
  stack.forEach((e) => (e.popped = true))
  let ran = false
  const run = () => {
    if (ran) return
    ran = true
    window.removeEventListener('popstate', run)
    window.clearTimeout(fallback)
    fn()
  }
  const fallback = window.setTimeout(run, 400)
  window.addEventListener('popstate', run)
  window.history.go(-d)
}

/** Drops an overlay marker left in the current history entry by a reload, so Back doesn't need an extra press. */
export function clearStaleOverlayMarker() {
  const s = window.history.state as Record<string, unknown> | null
  if (s && typeof s.__ov === 'number' && !stack.length) {
    const rest = { ...s }
    delete rest.__ov
    window.history.replaceState(rest, '')
  }
}

export function useBackClose(open: boolean, onClose: () => void) {
  const cb = useRef(onClose)
  useEffect(() => {
    cb.current = onClose
  })
  const entry = useRef<Entry | null>(null)
  useEffect(() => {
    if (!open) return
    let e = entry.current
    if (e && e.timer != null) {
      // StrictMode re-run: reuse the entry that is pending removal
      window.clearTimeout(e.timer)
      e.timer = undefined
    } else {
      // an overlay that closed in the same tick (scanner -> chat sheet): take over its history entry
      for (let i = stack.length - 1; i >= 0; i--) {
        const p = stack[i]
        if (p.timer == null) continue
        window.clearTimeout(p.timer)
        p.timer = undefined
        stack.splice(i, 1)
      }
      const depth = (stack.length ? stack[stack.length - 1].depth : 0) + 1
      if (depthOf(window.history.state) !== depth) window.history.pushState({ ...(window.history.state as object | null), __ov: depth }, '')
      e = { depth, close: () => cb.current() }
      entry.current = e
      stack.push(e)
      ensureListeners()
    }
    const mine = e
    return () => {
      mine.timer = window.setTimeout(() => {
        entry.current = null
        const i = stack.indexOf(mine)
        if (i >= 0) stack.splice(i, 1)
        if (i >= 0 && !mine.popped && depthOf(window.history.state) === mine.depth) window.history.back()
      }, 0)
    }
  }, [open])
}

/** Scroll lock + Back button + Escape for anything that overlays the page. */
export function useOverlay(open: boolean, onClose: () => void) {
  useLockScroll(open)
  useBackClose(open, onClose)
}
