import { useState } from 'react'
import { useNavigate } from 'react-router'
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
      <div className="overflow-hidden rounded-[32px] border border-line bg-card/80 backdrop-blur">
        <div className="flex items-center gap-5 p-5">
          <div className="flex h-[59.5px] w-[59.5px] shrink-0 items-center justify-center rounded-[26px] text-[24.5px] font-extrabold text-[#e8c872]" style={{ background: 'linear-gradient(135deg,#8a5a14,#4a3418)' }} aria-hidden>
            {initials}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-[18px] font-extrabold">{m?.name}</p>
            <p className="truncate text-[13.5px] text-muted">{m?.email}</p>
          </div>
          <button aria-expanded={open} aria-label={t('profile.info')} onClick={() => setOpen(!open)} className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-card2">
            <ChevronDown size={19} className={`transition-transform ${open ? 'rotate-180' : ''}`} />
          </button>
        </div>
        {open && m && (
          <div className="anim-fade border-t border-line bg-card px-6 pb-7 pt-5">
            <h3 className="text-[20px] font-bold">{t('profile.info')}</h3>
            <p className="mb-6 mt-2 text-[13.5px] leading-snug text-muted">{t('profile.infoSub')}</p>
            <div className="space-y-5">
              <Field label={t('profile.name')}>
                <TextInput value={name ?? m.name} onChange={(e) => setName(e.target.value)} />
              </Field>
              <Field label={t('profile.email')}>
                <TextInput type="email" value={email ?? m.email} onChange={(e) => setEmail(e.target.value)} />
              </Field>
              <button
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
        <Row icon={<User size={21} />} tint="#f59e0b" label={t('profile.goals')} onClick={() => navigate('/profile/goals')} />
        <Row icon={<Lightbulb size={21} />} tint="#8b5cf6" label={t('profile.memory')} onClick={() => navigate('/profile/memory')} />
        <Row icon={<Bell size={21} />} tint="#f43f5e" label={t('profile.notifications')} onClick={() => navigate('/profile/notifications')} />
        <Row
          icon={<Key size={21} />}
          tint="#10b981"
          label={t('profile.apiKey')}
          right={<span className="max-w-[83.5px] truncate text-[11.5px] text-muted">{m?.has_api_key ? m.api_key_hint : ''}</span>}
          onClick={() => navigate('/profile/api-key')}
        />
        <Row
          icon={<Globe size={21} />}
          tint="#0ea5e9"
          label={t('profile.language')}
          right={<span className="rounded-full bg-card2 px-4 py-2 text-[13.5px] font-bold text-muted">{i18n.language.toUpperCase()}</span>}
          onClick={() => changeLocale(i18n.language === 'uk' ? 'en' : 'uk')}
        />
      </Group>

      <Group title={t('profile.data')}>
        <DataActions />
      </Group>
    </div>
  )
}

