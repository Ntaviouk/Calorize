import { useTranslation } from 'react-i18next'
import { ExternalLink } from 'lucide-react'
import { ApiError } from '../../api/client'
import { useAiModels } from '../../api/hooks'
import type { AiProvider } from '../../api/types'
import { Card, Field, Skeleton, TextInput } from '../../components/ui'

export const PROVIDER_LIST: AiProvider[] = ['anthropic', 'gemini']

const KEY_URL: Record<AiProvider, string> = {
  anthropic: 'https://console.anthropic.com/settings/keys',
  gemini: 'https://aistudio.google.com/apikey',
}

export function providerName(t: (k: string) => string, p: AiProvider) {
  return t(p === 'anthropic' ? 'ai.anthropicName' : 'ai.geminiName')
}

/** Error text for a failed key save / model load. */
export function aiErrorText(t: (k: string) => string, e: unknown): string {
  if (e instanceof ApiError) {
    if (e.detail === 'invalid_api_key') return t('onb.keyInvalid')
    if (e.detail.startsWith('ai_error')) return e.detail.replace('ai_error:', '').trim() || t('errors.generic')
    const k = `errors.${e.detail}`
    const tr = t(k)
    return tr !== k ? tr : e.detail
  }
  return t('errors.network')
}

/* ---------- step 1: provider cards ---------- */
export function ProviderCards({ value, onChange }: { value: AiProvider | null; onChange: (p: AiProvider) => void }) {
  const { t } = useTranslation()
  return (
    <div role="radiogroup" className="space-y-3">
      {PROVIDER_LIST.map((p) => {
        const on = value === p
        return (
          <button
            key={p}
            data-testid={`provider-${p}`}
            role="radio"
            aria-checked={on}
            onClick={() => onChange(p)}
            className="choice w-full rounded-card p-5 text-left"
          >
            <p className="text-[16px] font-bold">{t(p === 'anthropic' ? 'ai.anthropicName' : 'ai.geminiName')}</p>
            <p className="mt-1 text-[13px] text-muted">{t(p === 'anthropic' ? 'ai.anthropicDesc' : 'ai.geminiDesc')}</p>
          </button>
        )
      })}
    </div>
  )
}

/* ---------- step 2: instructions + key input ---------- */
export function KeyFields({
  provider,
  value,
  onChange,
  error,
  savedHint,
}: {
  provider: AiProvider
  value: string
  onChange: (v: string) => void
  error?: string
  savedHint?: string | null
}) {
  const { t } = useTranslation()
  const steps = [`ai.${provider}Step1`, `ai.${provider}Step2`, `ai.${provider}Step3`]
  return (
    <>
      <Card className="mb-5 p-5">
        <ol className="space-y-3 text-[13px] text-muted">
          {steps.map((k, i) => (
            <li key={k} className="flex gap-3">
              <span className="font-display flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-sel/40 text-[15px] font-semibold text-sel">{i + 1}</span>
              <span className="pt-0.5">{t(k)}</span>
            </li>
          ))}
        </ol>
        <a href={KEY_URL[provider]} target="_blank" rel="noreferrer" className="mt-4 inline-flex items-center gap-2 font-bold text-accent">
          {t(`ai.${provider}Open`)} <ExternalLink size={13} />
        </a>
        {provider === 'gemini' && <p className="mt-4 rounded-input border border-line bg-card2 p-3 text-[12px] text-muted">{t('ai.geminiFree')}</p>}
      </Card>
      {savedHint && <p className="mb-3 px-1 text-[12px] text-muted">{t('ai.keySaved', { hint: savedHint })}</p>}
      <Field label={t('onb.keyLabel')}>
        <TextInput
          data-testid="api-key-input"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={t(provider === 'anthropic' ? 'ai.keyPlaceholderAnthropic' : 'ai.keyPlaceholderGemini')}
          autoComplete="off"
          spellCheck={false}
          className="font-mono"
        />
      </Field>
      {error && (
        <p role="alert" className="mt-3 px-1 text-sm font-semibold text-workout">
          {error}
        </p>
      )}
      <p className="mt-4 px-1 text-sm text-muted">{t('ai.keySub')}</p>
    </>
  )
}

/* ---------- step 3: model picker (nothing preselected) ---------- */
export function ModelPicker({ provider, value, onSelect, disabled }: { provider: AiProvider; value: string | null; onSelect: (id: string) => void; disabled?: boolean }) {
  const { t } = useTranslation()
  const q = useAiModels(provider)
  if (q.isLoading) return <Skeleton className="h-40" />
  if (q.isError)
    return (
      <div className="px-1">
        <p role="alert" className="text-sm font-semibold text-workout">
          {q.error instanceof ApiError && q.error.detail.startsWith('ai_error') ? aiErrorText(t, q.error) : t('ai.modelsError')}
        </p>
        <button className="mt-3 font-bold text-accent" onClick={() => q.refetch()}>
          {t('ai.retry')}
        </button>
      </div>
    )
  if (!q.data?.length) return <p className="px-1 text-muted">{t('ai.noModels')}</p>
  return (
    <div role="radiogroup" className="space-y-3">
      {q.data.map((m) => {
        const on = value === m.id
        return (
          <button
            key={m.id}
            data-testid={`model-${m.id}`}
            role="radio"
            aria-checked={on}
            disabled={disabled}
            onClick={() => onSelect(m.id)}
            className="choice w-full rounded-card p-4 text-left"
          >
            <div className="flex items-start gap-2">
              <p className="flex-1 text-[15px] font-bold leading-tight">{m.label}</p>
              {m.recommended && <span data-testid="model-recommended" className="shrink-0 rounded-full border border-accent/40 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-[0.06em] text-accent">{t('ai.recommended')}</span>}
            </div>
            {m.description && <p className="mt-1.5 line-clamp-3 text-[12.5px] leading-snug text-muted">{m.description}</p>}
            <p className="mt-2 text-[11.5px] font-semibold text-fg/80">{m.price_hint}</p>
          </button>
        )
      })}
    </div>
  )
}
