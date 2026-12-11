import { Link } from 'react-router'
import { useTranslation } from 'react-i18next'
import { Logo } from '../components/Logo'
import { setLocale } from '../i18n'

const SECTIONS = [1, 2, 3, 4, 5, 6, 7] as const

export default function PrivacyPage() {
  const { t, i18n } = useTranslation()
  return (
    <main className="page-bg min-h-dvh" data-testid="privacy-page">
      <div className="mx-auto w-full max-w-[365px] px-6 pb-12 lg:max-w-[640px]" style={{ paddingTop: 'calc(env(safe-area-inset-top) + 24px)' }}>
        <div className="flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2.5">
            <Logo size={38} />
            <span className="font-display text-[26px] font-semibold leading-none">Calorize</span>
          </Link>
          <div className="flex rounded-full border border-line bg-card p-1 text-[13px] font-bold" role="group" aria-label="Language">
            {(['uk', 'en'] as const).map((l) => (
              <button key={l} data-testid={`lang-${l}`} aria-pressed={i18n.language === l} onClick={() => setLocale(l)} className={`rounded-full px-3 py-1.5 transition-colors ${i18n.language === l ? 'bg-card2 text-sel shadow-[inset_0_0_0_1px_var(--line-strong)]' : 'text-muted'}`}>
                {l.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
        <h1 className="font-display mt-12 text-[40px] font-semibold leading-[1.05]">{t('privacy.title')}</h1>
        <p className="mt-3 text-[13px] text-muted">{t('privacy.updated')}</p>
        <p className="mt-5 text-[14px] leading-relaxed">{t('privacy.intro')}</p>
        {SECTIONS.map((n) => (
          <section key={n} className="mt-7">
            <h2 className="font-display text-[24px] font-semibold leading-tight">{t(`privacy.s${n}h`)}</h2>
            <p className="mt-2 text-[14px] leading-relaxed text-muted">
              {t(`privacy.s${n}p`)}
              {n === 7 && (
                <>
                  {' '}
                  <a href="mailto:dimasdaniuk@gmail.com" data-testid="privacy-email" className="font-bold text-accent">
                    dimasdaniuk@gmail.com
                  </a>{' '}
                  {t('privacy.or')}{' '}
                  <a href="https://github.com/Ntaviouk/Calorize/issues" target="_blank" rel="noopener noreferrer" data-testid="privacy-contact" className="font-bold text-accent">
                    {t('privacy.contact')}
                  </a>
                </>
              )}
            </p>
          </section>
        ))}
        <p className="mt-10 text-center text-[14px]">
          <Link to="/" data-testid="privacy-back" className="font-bold text-accent">
            {t('privacy.back')}
          </Link>
        </p>
      </div>
    </main>
  )
}
