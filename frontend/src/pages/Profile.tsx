import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { Bell, ChevronDown, Globe, Key, Lightbulb, User } from 'lucide-react'
import { useMe, usePatchMe } from '../api/hooks'
import { Field, PageTitle, Spinner, TextInput } from '../components/ui'
import { Group, Row } from '../components/Rows'
import { useFeedback } from '../lib/feedback'
import { usePrefs } from '../lib/theme'
import { DataActions } from './ProfileSubpages'

export default function ProfilePage() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const me = useMe()
  const patch = usePatchMe()
  const fb = useFeedback()
  const { changeLocale } = usePrefs()
  const [open, setOpen] = useState(false)
  const [name, setName] = useState<string | null>(null)
  const [email, setEmail] = useState<string | null>(null)
  const m = me.data
  const initials = (m?.name || m?.email || '?')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((s) => s[0].toUpperCase())
    .join('')
  return (
    <div>
      <PageTitle>{t('profile.title')}</PageTitle>
      <div className="overflow-hidden rounded-card border border-line bg-card">
        <div className="flex items-center gap-5 p-5">
          <div className="font-display flex h-[60px] w-[60px] shrink-0 items-center justify-center rounded-[20px] border border-sel/30 text-[26px] font-semibold text-sel" style={{ background: 'linear-gradient(160deg, var(--accent-d), var(--accent-dd))', color: '#e3cb93' }} aria-hidden>
            {initials}
          </div>
          <div className="min-w-0 flex-1">
            <p data-testid="profile-name" className="truncate text-[17px] font-bold">{m?.name}</p>
            <p data-testid="profile-email" className="truncate text-[13px] text-muted">{m?.email}</p>
          </div>
          <button data-testid="profile-info-toggle" aria-expanded={open} aria-label={t('profile.info')} onClick={() => setOpen(!open)} className="flex h-12 w-12 shrink-0 items-center justify-center rounded-input border border-line bg-card2 transition-transform active:scale-95">
            <ChevronDown size={19} className={`transition-transform ${open ? 'rotate-180' : ''}`} />
          </button>
        </div>
        {open && m && (
          <div className="anim-fade border-t border-line bg-card px-6 pb-7 pt-5">
            <h3 className="font-display text-[24px] font-semibold leading-tight">{t('profile.info')}</h3>
            <p className="mb-6 mt-2 text-[13px] leading-snug text-muted">{t('profile.infoSub')}</p>
            <div className="space-y-5">
              <Field label={t('profile.name')}>
                <TextInput data-testid="profile-name-input" value={name ?? m.name} onChange={(e) => setName(e.target.value)} />
              </Field>
              <Field label={t('profile.email')}>
                <TextInput data-testid="profile-email-input" type="email" value={email ?? m.email} onChange={(e) => setEmail(e.target.value)} />
              </Field>
              <button
                data-testid="profile-save"
                className="btn-primary flex items-center gap-2"
                disabled={patch.isPending}
                onClick={() => patch.mutate({ name: (name ?? m.name).trim(), email: (email ?? m.email).trim() }, { onSuccess: () => { fb.ok(t('common.saved')); setName(null); setEmail(null) }, onError: fb.error })}
              >
                {patch.isPending && <Spinner />}
                {t('common.save')}
              </button>
            </div>
          </div>
        )}
      </div>

      <Group title={t('profile.personal')}>
        <Row testId="profile-goals" icon={<User size={21} />} tint="var(--accent)" label={t('profile.goals')} onClick={() => navigate('/profile/goals')} />
        <Row testId="profile-memory" icon={<Lightbulb size={21} />} tint="var(--plum)" label={t('profile.memory')} onClick={() => navigate('/profile/memory')} />
        <Row testId="profile-notifications" icon={<Bell size={21} />} tint="var(--workout)" label={t('profile.notifications')} onClick={() => navigate('/profile/notifications')} />
        <Row
          testId="profile-apikey"
          icon={<Key size={21} />}
          tint="var(--ok)"
          label={t('profile.apiKey')}
          right={<span className="max-w-[84px] truncate font-mono text-[11px] text-muted">{m?.has_api_key ? m.api_key_hint : ''}</span>}
          onClick={() => navigate('/profile/api-key')}
        />
        <Row
          testId="profile-language"
          icon={<Globe size={21} />}
          tint="var(--water)"
          label={t('profile.language')}
          right={<span className="rounded-full border border-line bg-card2 px-3.5 py-1.5 text-[13px] font-bold text-muted">{i18n.language.toUpperCase()}</span>}
          onClick={() => changeLocale(i18n.language === 'uk' ? 'en' : 'uk')}
        />
      </Group>

      <Group title={t('profile.data')}>
        <DataActions />
      </Group>
      <p className="pt-2 text-center text-[12px]">
        <Link to="/privacy" data-testid="privacy-link" className="text-muted underline-offset-2 active:text-fg lg:hover:text-fg lg:hover:underline">
          {t('privacy.link')}
        </Link>
      </p>
    </div>
  )
}

