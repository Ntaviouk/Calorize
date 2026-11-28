import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Bell, Download, Lightbulb, LogOut, Trash2, Upload } from 'lucide-react'
import { api } from '../api/client'
import { useDeleteApiKey, useDeleteMe, useDeleteMemory, useLogout, useMe, useMemory, useNotifPrefs, usePatchMe, useSaveNotifPrefs, useSetApiKey } from '../api/hooks'
import { Card, Field, PageTitle, SectionHead, Select, Skeleton, Spinner, Toggle } from '../components/ui'
import type { AiProvider } from '../api/types'
import { KeyFields, ModelPicker, PROVIDER_LIST as AI_PROVIDERS, aiErrorText, providerName } from '../features/ai/AiSetup'
import { Group, Row } from '../components/Rows'
import { useFeedback } from '../lib/feedback'
import { fmtDate } from '../lib/date'

/* ---------- memory ---------- */
export function MemoryPage() {
  const { t, i18n } = useTranslation()
  const mem = useMemory()
  const del = useDeleteMemory()
  const fb = useFeedback()
  return (
    <div>
      <PageTitle>{t('memory.title')}</PageTitle>
      <p className="-mt-3 mb-5 px-1 text-muted">{t('memory.sub')}</p>
      {mem.isLoading && <Skeleton className="h-24" />}
      {mem.isError && <p className="px-1 text-muted">{t('memory.empty')}</p>}
      {mem.data?.length === 0 && <p className="px-1 text-muted">{t('memory.empty')}</p>}
      <ul className="space-y-3">
        {mem.data?.map((f) => (
          <li key={f.id} data-testid="memory-item" className="flex items-start gap-4 rounded-card border border-line bg-card p-4">
            <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-plum/15 text-plum">
              <Lightbulb size={16} />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-[14px] leading-snug">{f.fact}</span>
              <span className="mt-1 block text-[11px] text-muted">{fmtDate(f.created_at, i18n.language)}</span>
            </span>
            <button aria-label={t('common.delete')} className="p-2 text-muted" onClick={() => del.mutate(f.id, { onError: fb.error })}>
              <Trash2 size={14} />
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

/* ---------- notifications ---------- */
function b64ToBytes(s: string): Uint8Array<ArrayBuffer> {
  const pad = '='.repeat((4 - (s.length % 4)) % 4)
  const raw = atob((s + pad).replace(/-/g, '+').replace(/_/g, '/'))
  const out = new Uint8Array(new ArrayBuffer(raw.length))
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i)
  return out
}

async function getReg(): Promise<ServiceWorkerRegistration | null> {
  if (!('serviceWorker' in navigator)) return null
  return Promise.race([navigator.serviceWorker.ready, new Promise<null>((r) => setTimeout(() => r(null), 4000))])
}

export function NotificationsPage() {
  const { t } = useTranslation()
  const fb = useFeedback()
  const prefs = useNotifPrefs()
  const save = useSaveNotifPrefs()
  const [subscribed, setSubscribed] = useState(false)
  const [busy, setBusy] = useState(false)
  const supported = typeof Notification !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window
  const denied = supported && Notification.permission === 'denied'

  useEffect(() => {
    if (!supported) return
    void getReg().then((r) => r?.pushManager.getSubscription().then((s) => setSubscribed(!!s)))
  }, [supported])

  const subscribe = async () => {
    setBusy(true)
    try {
      const perm = await Notification.requestPermission()
      if (perm !== 'granted') return fb.err(t('notif.denied'))
      const reg = await getReg()
      if (!reg) return fb.err(t('notif.unsupported'))
      const { key } = await api.get<{ key: string }>('/notifications/vapid-public-key')
      const sub = (await reg.pushManager.getSubscription()) ?? (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(key) }))
      const j = sub.toJSON()
      await api.post('/notifications/subscribe', { endpoint: j.endpoint, keys: j.keys })
      setSubscribed(true)
      return true
    } catch (e) {
      fb.error(e)
    } finally {
      setBusy(false)
    }
  }
  const unsubscribe = async () => {
    const reg = await getReg()
    const sub = await reg?.pushManager.getSubscription()
    if (sub) {
      await api.post('/notifications/unsubscribe', { endpoint: sub.endpoint }).catch(() => undefined)
      await sub.unsubscribe()
    }
    setSubscribed(false)
  }

  const p = prefs.data
  const update = (patch: Partial<NonNullable<typeof p>>) => p && save.mutate({ ...p, ...patch }, { onError: fb.error })
  const hours = Array.from({ length: 24 }, (_, i) => i)
  return (
    <div>
      <PageTitle>{t('notif.title')}</PageTitle>
      {!supported && <p className="mb-4 rounded-input border border-line bg-card p-4 text-[14px] text-muted">{t('notif.unsupported')}</p>}
      {denied && <p className="mb-4 rounded-input border border-line bg-card p-4 text-[14px] text-workout">{t('notif.denied')}</p>}
      <Card className="mb-4 p-5">
        <div className="flex items-center gap-4">
          <span className="flex h-12 w-12 items-center justify-center rounded-full bg-workout/15 text-workout">
            <Bell size={18} />
          </span>
          <div className="flex-1">
            <p className="text-[14.5px] font-bold">{t('notif.water')}</p>
            <p className="text-[11.5px] text-muted">{t('notif.waterSub')}</p>
          </div>
          <Toggle
            label={t('notif.water')}
            checked={!!p?.water_enabled}
            onChange={async (v) => {
              if (v && supported && !subscribed) {
                const ok = await subscribe()
                if (!ok) return
              }
              update({ water_enabled: v })
            }}
          />
        </div>
        {p?.water_enabled && (
          <div className="anim-fade mt-5 grid grid-cols-3 gap-3">
            <Field label={t('notif.interval')}>
              <Select value={p.interval_minutes} onChange={(e) => update({ interval_minutes: +e.target.value })}>
                {[30, 45, 60, 90, 120, 180].map((n) => (
                  <option key={n} value={n}>
                    {t('notif.every', { n })}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('notif.from')}>
              <Select value={p.start_hour} onChange={(e) => update({ start_hour: +e.target.value })}>
                {hours.map((h) => (
                  <option key={h} value={h}>
                    {h}
                    {t('notif.hourSuffix')}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('notif.to')}>
              <Select value={p.end_hour} onChange={(e) => update({ end_hour: +e.target.value })}>
                {hours.map((h) => (
                  <option key={h} value={h}>
                    {h}
                    {t('notif.hourSuffix')}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
        )}
      </Card>
      {supported && (
        <div className="space-y-3">
          {!subscribed ? (
            <button className="btn-primary flex w-full items-center justify-center gap-2" disabled={busy || denied} onClick={() => void subscribe()}>
              {busy && <Spinner />}
              {t('notif.enable')}
            </button>
          ) : (
            <>
              <p className="px-1 text-sm font-semibold text-ok">{t('notif.subscribed')}</p>
              <button className="btn-ghost w-full" onClick={() => api.post('/notifications/test').then(() => fb.ok(t('notif.testSent')), fb.error)}>
                {t('notif.test')}
              </button>
              <button className="w-full py-3 font-semibold text-muted" onClick={() => void unsubscribe()}>
                {t('common.delete')}
              </button>
            </>
          )}
        </div>
      )}
    </div>
  )
}

/* ---------- AI assistant (provider keys + model) ---------- */
function ProviderCard({ provider }: { provider: AiProvider }) {
  const { t } = useTranslation()
  const me = useMe()
  const setKey = useSetApiKey()
  const delKey = useDeleteApiKey()
  const patch = usePatchMe()
  const fb = useFeedback()
  const [open, setOpen] = useState(false)
  const [key, setKeyText] = useState('')
  const [err, setErr] = useState('')
  const m = me.data
  const info = m?.providers[provider]
  const isActive = m?.ai_provider === provider
  return (
    <Card data-testid={`provider-card-${provider}`} className={`mb-4 p-5 ${isActive ? '!border-sel' : ''}`}>
      <div className="flex items-center gap-2">
        <p className="flex-1 font-bold">{providerName(t, provider)}</p>
        {isActive && <span className="rounded-full border border-accent/40 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-[0.06em] text-accent">{t('ai.active')}</span>}
      </div>
      <p className="mt-1 font-mono text-[13px] text-muted">{info?.has_key ? info.hint : t('ai.keyNone')}</p>
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2">
        {info?.has_key && !isActive && (
          <button
            data-testid={`provider-use-${provider}`}
            className="font-bold text-accent"
            disabled={patch.isPending}
            onClick={() => patch.mutate({ ai_provider: provider }, { onSuccess: () => fb.ok(t('ai.switched')), onError: fb.error })}
          >
            {t('ai.use')}
          </button>
        )}
        <button data-testid={`provider-key-toggle-${provider}`} className="font-bold text-accent" onClick={() => { setOpen((v) => !v); setErr('') }}>
          {info?.has_key ? t('key.replace') : t('key.addKey')}
        </button>
        {info?.has_key && (
          <button
            className="font-semibold text-workout"
            onClick={async () => {
              if (await fb.confirm(t('key.removeConfirm'), { danger: true, okLabel: t('common.delete') })) delKey.mutate(provider, { onError: fb.error })
            }}
          >
            {t('key.remove')}
          </button>
        )}
      </div>
      {open && (
        <div className="mt-4">
          <KeyFields provider={provider} value={key} onChange={setKeyText} error={err} />
          <button
            data-testid="provider-key-save"
            className="btn-primary mt-4 flex w-full items-center justify-center gap-2"
            disabled={!key.trim() || setKey.isPending}
            onClick={() => {
              setErr('')
              setKey.mutate({ provider, api_key: key.trim() }, {
                onSuccess: () => { setKeyText(''); setOpen(false); fb.ok(t('key.replaced')) },
                onError: (e) => setErr(aiErrorText(t, e)),
              })
            }}
          >
            {setKey.isPending && <Spinner />}
            {t('onb.keyCheck')}
          </button>
        </div>
      )}
    </Card>
  )
}

export function ApiKeyPage() {
  const { t } = useTranslation()
  const me = useMe()
  const patch = usePatchMe()
  const fb = useFeedback()
  const m = me.data
  const active = m?.ai_provider && m.providers[m.ai_provider].has_key ? m.ai_provider : null
  return (
    <div>
      <PageTitle>{t('ai.title')}</PageTitle>
      <Card className="mb-5 p-5">
        <p className="eyebrow">{t('ai.activeProvider').toUpperCase()}</p>
        <p data-testid="ai-active-provider" className="mt-1 text-[16px] font-bold">{active ? providerName(t, active) : t('ai.notChosen')}</p>
        <p className="eyebrow mt-4">{t('ai.activeModel').toUpperCase()}</p>
        <p data-testid="ai-active-model" className="mt-1 font-mono text-[13.5px]">{active && m?.ai_model ? m.ai_model : t('ai.notChosen')}</p>
        {active && !m?.ai_model && <p className="mt-3 text-[12px] font-semibold text-workout">{t('ai.needModel')}</p>}
      </Card>
      <SectionHead title={t('ai.providers')} />
      {AI_PROVIDERS.map((p) => (
        <ProviderCard key={p} provider={p} />
      ))}
      {active && (
        <>
          <SectionHead title={t('ai.modelTitle')} sub={t('ai.modelSub')} />
          <ModelPicker
            key={active}
            provider={active}
            value={m?.ai_model ?? null}
            disabled={patch.isPending}
            onSelect={(id) => id !== m?.ai_model && patch.mutate({ ai_model: id }, { onSuccess: () => fb.ok(t('key.modelSaved')), onError: fb.error })}
          />
        </>
      )}
    </div>
  )
}
/* ---------- data ---------- */
export function DataActions() {
  const { t } = useTranslation()
  const fb = useFeedback()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const logout = useLogout()
  const delMe = useDeleteMe()
  const file = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState<string | null>(null)

  const doExport = async () => {
    setBusy('export')
    try {
      const blob = await api.get<Blob>('/export')
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'calorize-data.json'
      a.click()
      setTimeout(() => URL.revokeObjectURL(url), 5000)
    } catch {
      fb.err(t('profile.exportFail'))
    } finally {
      setBusy(null)
    }
  }
  const doImport = async (f: File) => {
    setBusy('import')
    try {
      const fd = new FormData()
      fd.append('file', f, f.name)
      await api.post('/import', fd)
      await qc.invalidateQueries()
      fb.ok(t('profile.importOk'))
    } catch {
      fb.err(t('profile.importFail'))
    } finally {
      setBusy(null)
    }
  }
  return (
    <>
      <Row testId="profile-export" icon={busy === 'export' ? <Spinner /> : <Download size={21} />} tint="var(--accent)" label={t('profile.export')} onClick={doExport} />
      <Row testId="profile-import" icon={busy === 'import' ? <Spinner /> : <Upload size={21} />} tint="var(--water)" label={t('profile.import')} onClick={() => file.current?.click()} />
      <input
        data-testid="profile-import-input"
        ref={file}
        type="file"
        accept="application/json,.json"
        hidden
        onChange={(e) => {
          const f = e.target.files?.[0]
          e.target.value = ''
          if (f) void doImport(f)
        }}
      />
      <Row
        testId="profile-logout"
        icon={<LogOut size={21} />}
        tint="var(--muted)"
        label={t('profile.logout')}
        onClick={() => logout.mutate(undefined, { onSettled: () => navigate('/login') })}
      />
      <Row
        testId="profile-delete"
        danger
        icon={<Trash2 size={21} />}
        tint="var(--workout)"
        label={t('profile.deleteAccount')}
        onClick={async () => {
          if (!(await fb.confirm(t('profile.deleteConfirm1'), { danger: true, okLabel: t('common.delete') }))) return
          if (!(await fb.confirm(t('profile.deleteConfirm2'), { danger: true, okLabel: t('profile.deleteAccount') }))) return
          delMe.mutate(undefined, {
            onSuccess: () => {
              qc.clear()
              // a full navigation: the confirm dialogs' pending history.back() must not undo an in-app one
              window.location.assign('/login')
            },
            onError: fb.error,
          })
        }}
      />
    </>
  )
}

export function DataPage() {
  const { t } = useTranslation()
  return (
    <div>
      <PageTitle>{t('profile.data')}</PageTitle>
      <Group title="">
        <DataActions />
      </Group>
    </div>
  )
}
