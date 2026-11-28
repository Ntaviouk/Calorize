import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import uk from './uk'
import en from './en'
import type { Locale } from '../api/types'

export function storedLocale(): Locale {
  try {
    const v = localStorage.getItem('calorize.locale')
    if (v === 'en' || v === 'uk') return v
  } catch {
    /* ignore */
  }
  return 'uk'
}

void i18n.use(initReactI18next).init({
  resources: { uk: { translation: uk }, en: { translation: en } },
  lng: storedLocale(),
  fallbackLng: 'uk',
  interpolation: { escapeValue: false },
  returnObjects: false,
})

// the static index.html says lang="uk"; keep <html lang> in step with the stored locale from the first paint
document.documentElement.lang = storedLocale()

export function setLocale(l: Locale) {
  try {
    localStorage.setItem('calorize.locale', l)
  } catch {
    /* ignore */
  }
  document.documentElement.lang = l
  void i18n.changeLanguage(l)
}

export default i18n
