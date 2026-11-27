import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Bell, Download, Lightbulb, LogOut, Trash2, Upload } from 'lucide-react'
import { api } from '../api/client'
import { useDeleteApiKey, useDeleteMe, useDeleteMemory, useLogout, useMe, useMemory, useNotifPrefs, usePatchMe, useSaveNotifPrefs, useSetApiKey } from '../api/hooks'
import { Card, Field, PageTitle, Select, Skeleton, Spinner, TextInput, Toggle } from '../components/ui'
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
          <li key={f.id} className="flex items-start gap-4 rounded-[24px] bg-card p-4">
            <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#8b5cf6]/20 text-[#8b5cf6]">
              <Lightbulb size={16} />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-[13px] leading-snug">{f.fact}</span>
              <span className="block text-[10px] text-muted">{fmtDate(f.created_at, i18n.language)}</span>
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
      {!supported && <p className="mb-4 rounded-2xl bg-card p-4 text-muted">{t('notif.unsupported')}</p>}
      {denied && <p className="mb-4 rounded-2xl bg-card p-4 text-workout">{t('notif.denied')}</p>}
      <Card className="mb-4 p-5">
        <div className="flex items-center gap-4">
          <span className="flex h-12 w-12 items-center justify-center rounded-full bg-[#f43f5e]/20 text-[#f43f5e]">
            <Bell size={18} />
          </span>
          <div className="flex-1">
            <p className="text-[14.5px] font-bold">{t('notif.water')}</p>
            <p className="text-[10.5px] text-muted">{t('notif.waterSub')}</p>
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

/* ---------- API key ---------- */
const MODELS = ['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5']

export function ApiKeyPage() {
  const { t } = useTranslation()
  const me = useMe()
  const setKey = useSetApiKey()
  const delKey = useDeleteApiKey()
  const patch = usePatchMe()
  const fb = useFeedback()
  const [key, setKeyText] = useState('')
  const [err, setErr] = useState('')
  const m = me.data
  return (
    <div>
      <PageTitle>{t('key.title')}</PageTitle>
      <Card className="mb-5 p-5">
        <p className="text-[10.5px] font-bold tracking-wide text-muted">{t('key.current')}</p>
        <p className="mt-1 font-mono text-[13.5px]">{m?.has_api_key ? m.api_key_hint : t('key.none')}</p>
        <p className="mt-3 text-[10.5px] text-muted">{t('key.hint')}</p>
      </Card>
      <Field label={t('key.replace')}>
        <TextInput value={key} onChange={(e) => setKeyText(e.target.value)} placeholder="sk-ant-…" autoComplete="off" spellCheck={false} className="font-mono" />
      </Field>
      {err && <p role="alert" className="mt-2 px-1 text-sm font-semibold text-workout">{err}</p>}
      <button
        className="btn-primary mt-4 flex w-full items-center justify-center gap-2"
        disabled={!key.trim() || setKey.isPending}
        onClick={() => {
          setErr('')
          setKey.mutate(key.trim(), { onSuccess: () => { setKeyText(''); fb.ok(t('key.replaced')) }, onError: () => setErr(t('onb.keyInvalid')) })
        }}
      >
        {setKey.isPending && <Spinner />}
        {m?.has_api_key ? t('key.replace') : t('key.addKey')}
      </button>
      {m?.has_api_key && (
        <button
          className="mt-3 w-full py-3 font-semibold text-workout"
          onClick={async () => {
            if (await fb.confirm(t('key.removeConfirm'), { danger: true, okLabel: t('common.delete') })) delKey.mutate(undefined, { onError: fb.error })
          }}
        >
          {t('key.remove')}
        </button>
      )}
      <Field label={t('key.model')} className="mt-8">
        <Select value={m?.ai_model ?? MODELS[0]} onChange={(e) => patch.mutate({ ai_model: e.target.value }, { onSuccess: () => fb.ok(t('key.modelSaved')), onError: fb.error })}>
          {MODELS.map((x) => (
            <option key={x} value={x}>
              {t(`models.${x}`)}
            </option>
          ))}
        </Select>
      </Field>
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
      <Row icon={busy === 'export' ? <Spinner /> : <Download size={21} />} tint="#f59e0b" label={t('profile.export')} onClick={doExport} />
      <Row icon={busy === 'import' ? <Spinner /> : <Upload size={21} />} tint="#0ea5e9" label={t('profile.import')} onClick={() => file.current?.click()} />
      <input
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
        icon={<LogOut size={21} />}
        tint="#8e8e93"
        label={t('profile.logout')}
        onClick={() => logout.mutate(undefined, { onSettled: () => navigate('/login') })}
      />
      <Row
        danger
        icon={<Trash2 size={21} />}
        tint="#e11d48"
        label={t('profile.deleteAccount')}
        onClick={async () => {
          if (!(await fb.confirm(t('profile.deleteConfirm1'), { danger: true, okLabel: t('common.delete') }))) return
          if (!(await fb.confirm(t('profile.deleteConfirm2'), { danger: true, okLabel: t('profile.deleteAccount') }))) return
          delMe.mutate(undefined, {
            onSuccess: () => {
              qc.clear()
              navigate('/login')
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
