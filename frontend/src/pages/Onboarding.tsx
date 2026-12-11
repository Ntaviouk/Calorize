import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { useCompleteOnboarding, useLogout, useMe, usePatchMe, useProfile, useSetApiKey } from '../api/hooks'
import type { AiProvider } from '../api/types'
import { KeyFields, ModelPicker, ProviderCards, aiErrorText, providerName } from '../features/ai/AiSetup'
import { Logo } from '../components/Logo'
import { Card, ProgressBar, SectionHead, Spinner, Stepper } from '../components/ui'
import { ActivityCards, BasicsCard, DirectionSection, PlanCard, useAutosave } from '../features/goals/GoalParts'
import { useFeedback } from '../lib/feedback'
import { closeOverlaysThen } from '../lib/overlay'
import { useUnits } from '../lib/units'

function Frame({ step, title, sub, children, footer }: { step: number; title: string; sub: string; children: ReactNode; footer: ReactNode }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const logout = useLogout()
  return (
    <div className="page-bg min-h-dvh">
      <div className="mx-auto w-full max-w-[365px] px-4 lg:max-w-[440px]" style={{ paddingTop: 'calc(env(safe-area-inset-top) + 20px)', paddingBottom: 'calc(env(safe-area-inset-bottom) + 150px)' }}>
        <div className="mb-6 flex items-center gap-4">
          <Logo size={34} />
          <div className="flex-1">
            <p className="eyebrow mb-2">{t('onb.stepOf', { n: step, total: 4 })}</p>
            <ProgressBar pct={(step / 4) * 100} height={5} />
          </div>
        </div>
        <h1 className="font-display px-1 text-[34px] font-semibold leading-[1.1]">{title}</h1>
        <p className="mb-6 mt-2 px-1 text-[14px] leading-snug text-muted">{sub}</p>
        {children}
      </div>
      <div className="fixed inset-x-0 bottom-0 z-10 flex justify-center" style={{ background: 'linear-gradient(to top, var(--bg) 60%, transparent)' }}>
        <div className="w-full max-w-[365px] px-4 pt-6 lg:max-w-[440px]" style={{ paddingBottom: 'calc(env(safe-area-inset-bottom) + 16px)' }}>
          {footer}
          <button
            data-testid="onb-logout"
            className="mx-auto mt-1 block px-2 py-1.5 text-xs font-semibold text-muted! transition-colors active:text-fg! lg:hover:text-fg!"
            disabled={logout.isPending}
            onClick={() => logout.mutate(undefined, { onSettled: () => closeOverlaysThen(() => navigate('/login')) })}
          >
            {t('onb.otherAccount')}
          </button>
        </div>
      </div>
    </div>
  )
}

export function OnboardingKey() {
  const { t } = useTranslation()
  const me = useMe()
  const setKey = useSetApiKey()
  const patch = usePatchMe()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const m = me.data
  // resume: a saved key for the active provider but no model yet -> straight to the model picker
  const resume = !!(m?.ai_provider && m.providers[m.ai_provider].has_key && !m.ai_model)
  const [sub, setSub] = useState<0 | 1 | 2>(resume ? 2 : 0)
  const [provider, setProvider] = useState<AiProvider | null>(resume ? m!.ai_provider : null)
  const [model, setModel] = useState<string | null>(null)
  const [key, setKeyText] = useState('')
  const [err, setErr] = useState('')
  const saved = provider ? m?.providers[provider] : undefined

  const pickProvider = () => {
    if (!provider) return
    setErr('')
    if (saved?.has_key) {
      patch.mutate({ ai_provider: provider }, { onSuccess: () => setSub(2), onError: (e) => setErr(aiErrorText(t, e)) })
    } else setSub(1)
  }
  const submitKey = () => {
    if (!provider) return
    setErr('')
    if (!key.trim()) {
      if (saved?.has_key) pickProvider()
      return
    }
    setKey.mutate({ provider, api_key: key.trim() }, { onSuccess: () => { setKeyText(''); setSub(2) }, onError: (e) => setErr(aiErrorText(t, e)) })
  }
  const submitModel = () => {
    if (!model) return
    setErr('')
    patch.mutate({ ai_model: model }, {
      onSuccess: async () => {
        await qc.refetchQueries({ queryKey: ['me'] })
        navigate('/onboarding/profile')
      },
      onError: (e) => setErr(aiErrorText(t, e)),
    })
  }
  const busy = setKey.isPending || patch.isPending
  const footerBtn = (label: string, onClick: () => void, disabled: boolean) => (
    <button data-testid="onb-next" className="btn-primary flex w-full items-center justify-center gap-2" disabled={disabled || busy} onClick={onClick}>
      {busy && <Spinner />}
      {label}
    </button>
  )
  const back = (to: 0 | 1) => (
    <button data-testid="onb-back" className="mb-4 px-1 text-sm font-semibold text-muted" onClick={() => { setErr(''); setSub(to) }}>
      ← {t('ai.back')}
    </button>
  )

  if (sub === 0)
    return (
      <Frame step={1} title={t('ai.chooseTitle')} sub={t('ai.chooseSub')} footer={footerBtn(t('ai.continue'), pickProvider, !provider)}>
        <ProviderCards value={provider} onChange={setProvider} />
        {err && <p role="alert" className="mt-3 px-1 text-sm font-semibold text-workout">{err}</p>}
      </Frame>
    )
  if (sub === 1 && provider)
    return (
      <Frame
        step={1}
        title={t('ai.keyTitle', { provider: providerName(t, provider) })}
        sub={t('ai.title')}
        footer={footerBtn(t('onb.keyCheck'), submitKey, !key.trim() && !saved?.has_key)}
      >
        {back(0)}
        <KeyFields provider={provider} value={key} onChange={setKeyText} error={err} savedHint={saved?.has_key ? saved.hint : null} />
      </Frame>
    )
  return (
    <Frame step={1} title={t('ai.modelTitle')} sub={t('ai.modelSub')} footer={footerBtn(t('ai.continue'), submitModel, !model)}>
      {back(saved?.has_key ? 0 : 1)}
      {provider && <ModelPicker provider={provider} value={model} onSelect={setModel} />}
      {err && <p role="alert" className="mt-3 px-1 text-sm font-semibold text-workout">{err}</p>}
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
        <button data-testid="onb-next" className="btn-primary flex w-full items-center justify-center gap-2" disabled={busy || !p} onClick={next}>
          {busy && <Spinner />}
          {t('common.continue')}
        </button>
      }
    >
      <BasicsCard autosave={autosave} />
      <SectionHead title={t('goals.now')} />
      <Card className="p-5">
        <Stepper testId="current-weight" label={t('goals.now')} value={w != null ? u.w(w) : null} unit={u.wLabel} min={20} max={400} onChange={(v) => setW(u.toKg(v))} onCommit={(v) => autosave({ current_weight_kg: u.toKg(v) })} />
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
        <button data-testid="onb-next" className="btn-primary flex w-full items-center justify-center gap-2" disabled={busy || !p?.goal} onClick={next}>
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
          data-testid="onb-finish"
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
