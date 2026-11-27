import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { ExternalLink } from 'lucide-react'
import { ApiError } from '../api/client'
import { useCompleteOnboarding, useProfile, useSetApiKey } from '../api/hooks'
import { Logo } from '../components/Logo'
import { Card, Field, ProgressBar, SectionHead, Spinner, Stepper, TextInput } from '../components/ui'
import { ActivityCards, BasicsCard, DirectionSection, PlanCard, useAutosave } from '../features/goals/GoalParts'
import { useFeedback } from '../lib/feedback'
import { useUnits } from '../lib/units'

function Frame({ step, title, sub, children, footer }: { step: number; title: string; sub: string; children: ReactNode; footer: ReactNode }) {
  const { t } = useTranslation()
  return (
    <div className="page-bg min-h-dvh">
      <div className="mx-auto w-full max-w-[365px] px-4" style={{ paddingTop: 'calc(env(safe-area-inset-top) + 20px)', paddingBottom: 'calc(env(safe-area-inset-bottom) + 120px)' }}>
        <div className="mb-6 flex items-center gap-4">
          <Logo size={32} />
          <div className="flex-1">
            <p className="mb-2 text-sm font-semibold text-muted">{t('onb.stepOf', { n: step, total: 4 })}</p>
            <ProgressBar pct={(step / 4) * 100} color="#f59e0b" height={6} />
          </div>
        </div>
        <h1 className="px-1 text-[24.5px] font-extrabold leading-tight tracking-tight">{title}</h1>
        <p className="mb-6 mt-2 px-1 text-[13px] text-muted">{sub}</p>
        {children}
      </div>
      <div className="fixed inset-x-0 bottom-0 z-10 flex justify-center" style={{ background: 'linear-gradient(to top, var(--bg) 60%, transparent)' }}>
        <div className="w-full max-w-[365px] px-4 pt-6" style={{ paddingBottom: 'calc(env(safe-area-inset-bottom) + 16px)' }}>
          {footer}
        </div>
      </div>
    </div>
  )
}

export function OnboardingKey() {
  const { t } = useTranslation()
  const setKey = useSetApiKey()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [key, setKeyText] = useState('')
  const [err, setErr] = useState('')
  const submit = () => {
    setErr('')
    setKey.mutate(key.trim(), {
      onSuccess: async () => {
        await qc.refetchQueries({ queryKey: ['me'] })
        navigate('/onboarding/profile')
      },
      onError: (e) => setErr(e instanceof ApiError && (e.detail === 'invalid_api_key' || e.status === 400) ? t('onb.keyInvalid') : e instanceof ApiError ? e.detail : t('errors.network')),
    })
  }
  return (
    <Frame
      step={1}
      title={t('onb.keyTitle')}
      sub={t('onb.keySub')}
      footer={
        <button className="btn-primary flex w-full items-center justify-center gap-2" disabled={!key.trim().startsWith('sk-') || setKey.isPending} onClick={submit}>
          {setKey.isPending && <Spinner />}
          {t('onb.keyCheck')}
        </button>
      }
    >
      <Card className="mb-5 p-5">
        <p className="mb-3 font-bold">{t('onb.keyHow')}</p>
        <ol className="space-y-3 text-[12px] text-muted">
          {['onb.keyStep1', 'onb.keyStep2', 'onb.keyStep3'].map((k, i) => (
            <li key={k} className="flex gap-3">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-card2 text-sm font-bold text-fg">{i + 1}</span>
              <span className="pt-0.5">{t(k)}</span>
            </li>
          ))}
        </ol>
        <a href="https://console.anthropic.com/settings/keys" target="_blank" rel="noreferrer" className="mt-4 inline-flex items-center gap-2 font-bold text-accent">
          {t('onb.keyOpen')} <ExternalLink size={13} />
        </a>
      </Card>
      <Field label={t('onb.keyLabel')}>
        <TextInput value={key} onChange={(e) => setKeyText(e.target.value)} placeholder={t('onb.keyPlaceholder')} autoComplete="off" spellCheck={false} className="font-mono" />
      </Field>
      {err && (
        <p role="alert" className="mt-3 px-1 text-sm font-semibold text-workout">
          {err}
        </p>
      )}
      <p className="mt-4 px-1 text-sm text-muted">{t('onb.keyNote')}</p>
    </Frame>
  )
}

export function OnboardingProfile() {
  const { t } = useTranslation()
  const autosave = useAutosave()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const fb = useFeedback()
  const { data: p } = useProfile()
  const u = useUnits()
  const [busy, setBusy] = useState(false)
  const [w, setW] = useState<number | null>(null)
  const init = useRef(false)
  useEffect(() => {
    if (p && !init.current) {
      init.current = true
      setW(p.current_weight_kg ?? 70)
      if (!p.current_weight_kg) autosave({ current_weight_kg: 70 })
      if (!p.activity_coefficient) autosave({ activity_coefficient: 1.375 })
    }
  }, [p]) // eslint-disable-line
  const next = async () => {
    setBusy(true)
    try {
      await autosave.flushAsync()
      await qc.refetchQueries({ queryKey: ['me'] })
      const me = qc.getQueryData<{ onboarding: { has_profile: boolean } }>(['me'])
      if (!me?.onboarding.has_profile) fb.err(t('errors.generic'))
      else navigate('/onboarding/goal')
    } catch (e) {
      fb.error(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Frame
      step={2}
      title={t('onb.profileTitle')}
      sub={t('onb.profileSub')}
      footer={
        <button className="btn-primary flex w-full items-center justify-center gap-2" disabled={busy || !p} onClick={next}>
          {busy && <Spinner />}
          {t('common.continue')}
        </button>
      }
    >
      <BasicsCard autosave={autosave} />
      <SectionHead title={t('goals.now')} />
      <Card className="p-5">
        <Stepper label={t('goals.now')} value={w != null ? u.w(w) : null} unit={u.wLabel} min={20} max={400} onChange={(v) => setW(u.toKg(v))} onCommit={(v) => autosave({ current_weight_kg: u.toKg(v) })} />
      </Card>
      <ActivityCards autosave={autosave} />
    </Frame>
  )
}

export function OnboardingGoal() {
  const { t } = useTranslation()
  const autosave = useAutosave()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const fb = useFeedback()
  const { data: p } = useProfile()
  const [busy, setBusy] = useState(false)
  const init = useRef(false)
  useEffect(() => {
    if (p && !init.current) {
      init.current = true
      const patch: Record<string, unknown> = {}
      if (p.target_kg == null && p.current_weight_kg != null) patch.target_kg = p.current_weight_kg
      if (p.pace == null) {
        patch.pace = 'confident'
        patch.kcal_adjustment = 400
      }
      if (Object.keys(patch).length) autosave(patch, 0)
    }
  }, [p]) // eslint-disable-line
  const next = async () => {
    setBusy(true)
    try {
      await autosave.flushAsync()
      await qc.refetchQueries({ queryKey: ['me'] })
      const me = qc.getQueryData<{ onboarding: { has_goal: boolean } }>(['me'])
      if (!me?.onboarding.has_goal) fb.err(t('errors.generic'))
      else navigate('/onboarding/plan')
    } catch (e) {
      fb.error(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Frame
      step={3}
      title={t('onb.goalTitle')}
      sub={t('onb.goalSub')}
      footer={
        <button className="btn-primary flex w-full items-center justify-center gap-2" disabled={busy || !p?.goal} onClick={next}>
          {busy && <Spinner />}
          {t('common.continue')}
        </button>
      }
    >
      <DirectionSection autosave={autosave} />
    </Frame>
  )
}

export function OnboardingPlan() {
  const { t } = useTranslation()
  const autosave = useAutosave()
  const done = useCompleteOnboarding()
  const navigate = useNavigate()
  const fb = useFeedback()
  return (
    <Frame
      step={4}
      title={t('onb.planTitle')}
      sub=""
      footer={
        <button
          className="btn-primary flex w-full items-center justify-center gap-2"
          disabled={done.isPending}
          onClick={() => done.mutate(undefined, { onSuccess: () => navigate('/', { replace: true }), onError: fb.error })}
        >
          {done.isPending && <Spinner />}
          {t('onb.toDiary')}
        </button>
      }
    >
      <PlanCard autosave={autosave} compact />
    </Frame>
  )
}
