import { useEffect } from 'react'
import { useLocation } from 'react-router'
import { useTranslation } from 'react-i18next'

const ORIGIN = 'https://calorize.ntaviouk.xyz'
const PUBLIC: Record<string, 'login' | 'register' | 'privacy'> = { '/login': 'login', '/register': 'register', '/privacy': 'privacy' }

function head(selector: string, create: () => HTMLElement): HTMLElement {
  let el = document.head.querySelector<HTMLElement>(selector)
  if (!el) {
    el = create()
    document.head.appendChild(el)
  }
  return el
}

function setMeta(attr: 'name' | 'property', key: string, content: string) {
  const el = head(`meta[${attr}="${key}"]`, () => {
    const m = document.createElement('meta')
    m.setAttribute(attr, key)
    return m
  })
  el.setAttribute('content', content)
}

/** Per-route title, description, canonical and robots. Only login, register and privacy are indexable. */
export function useRouteSeo() {
  const { pathname } = useLocation()
  const { t, i18n } = useTranslation()
  useEffect(() => {
    const page = PUBLIC[pathname.replace(/\/$/, '')]
    const title = t(page ? `seo.${page}Title` : 'seo.appTitle')
    const desc = t(page ? `seo.${page}Desc` : 'seo.appDesc')
    document.title = title
    setMeta('name', 'description', desc)
    setMeta('name', 'robots', page ? 'index, follow' : 'noindex, nofollow')
    setMeta('property', 'og:title', title)
    setMeta('property', 'og:description', desc)
    setMeta('name', 'twitter:title', title)
    setMeta('name', 'twitter:description', desc)
    const url = `${ORIGIN}${page ? pathname.replace(/\/$/, '') : '/login'}`
    setMeta('property', 'og:url', url)
    const link = head('link[rel="canonical"]', () => {
      const l = document.createElement('link')
      l.rel = 'canonical'
      return l
    })
    link.setAttribute('href', url)
  }, [pathname, t, i18n.language])
}
