import { useCallback, useEffect } from 'react'
import { useMe, usePatchMe, useProfile, useSaveProfile } from '../api/hooks'
import type { Theme } from '../api/types'
import { setLocale, storedLocale } from '../i18n'
import type { Locale } from '../api/types'

export function applyTheme(t: Theme) {
  document.documentElement.setAttribute('data-theme', t)
  try {
    localStorage.setItem('calorize.theme', t)
  } catch {
    /* ignore */
  }
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', t === 'dark' ? '#0c1d18' : '#f3efe4')
}
export function currentTheme(): Theme {
  return document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark'
}

/** Syncs server-side theme/locale into the UI after login, exposes setters that also persist. */
export function usePrefs() {
  const me = useMe()
  const profile = useProfile()
  const patchMe = usePatchMe()
  const saveProfile = useSaveProfile()

  useEffect(() => {
    if (me.data && me.data.locale !== storedLocale()) setLocale(me.data.locale)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [me.data?.locale])
  useEffect(() => {
    const t = profile.data?.theme
    if (t && t !== currentTheme()) applyTheme(t)
  }, [profile.data?.theme])

  const changeTheme = useCallback(
    (t: Theme) => {
      applyTheme(t)
      saveProfile.mutate({ theme: t })
    },
    [saveProfile],
  )
  const changeLocale = useCallback(
    (l: Locale) => {
      setLocale(l)
      patchMe.mutate({ locale: l })
    },
    [patchMe],
  )
  return { changeTheme, changeLocale }
}
