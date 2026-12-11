import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api/client'
import { useAuthConfig, useGoogleLogin, useLogin, useRegister } from '../api/hooks'
import { Logo } from '../components/Logo'
import { Field, Spinner, TextInput } from '../components/ui'
import { useFeedback } from '../lib/feedback'
import { setLocale } from '../i18n'

interface GIS {
  accounts: { id: { initialize: (o: { client_id: string; callback: (r: { credential: string }) => void }) => void; renderButton: (el: HTMLElement, o: Record<string, unknown>) => void } }
}

function loadGis(): Promise<void> {
  return new Promise((res, rej) => {
    if ((window as unknown as { google?: GIS }).google?.accounts) return res()
    const s = document.createElement('script')
    s.src = 'https://accounts.google.com/gsi/client'
    s.async = true
    s.onload = () => res()
    s.onerror = () => rej(new Error('gis'))
    document.head.appendChild(s)
  })
}

function GoogleButton() {
  const cfg = useAuthConfig()
  const google = useGoogleLogin()
  const navigate = useNavigate()
  const fb = useFeedback()
  const { t, i18n } = useTranslation()
  const ref = useRef<HTMLDivElement>(null)
  const id = cfg.data?.google_client_id
  useEffect(() => {
    if (!id) return
    let dead = false
    loadGis()
      .then(() => {
        if (dead || !ref.current) return
        const g = (window as unknown as { google: GIS }).google
        g.accounts.id.initialize({
          client_id: id,
          callback: (r) =>
            google.mutate(r.credential, {
              onSuccess: () => navigate('/', { replace: true }),
              onError: () => fb.err(t('auth.googleFail')),
            }),
        })
        g.accounts.id.renderButton(ref.current, { theme: 'filled_black', size: 'large', text: 'continue_with', shape: 'pill', width: Math.min(ref.current.clientWidth || 360, 400), locale: i18n.language })
      })
      .catch(() => undefined)
    return () => {
      dead = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, i18n.language])
  if (!id) return null
  return (
    <>
      <div className="my-6 flex items-center gap-3 text-sm text-muted">
        <span className="h-px flex-1 bg-line" />
        {t('common.or')}
        <span className="h-px flex-1 bg-line" />
      </div>
      <div className="flex justify-center" aria-label={t('auth.google')}>
        <div ref={ref} className="w-full max-w-[304px] [color-scheme:light]" />
      </div>
    </>
  )
}

function AuthFrame({ title, sub, children, footer }: { title: string; sub: string; children: React.ReactNode; footer: React.ReactNode }) {
  const { t, i18n } = useTranslation()
  return (
    <main className="page-bg min-h-dvh">
      <div className="mx-auto flex min-h-dvh w-full max-w-[365px] flex-col lg:max-w-[440px] px-6 pb-10" style={{ paddingTop: 'calc(env(safe-area-inset-top) + 24px)' }}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Logo size={38} />
            <span className="font-display text-[26px] font-semibold leading-none">Calorize</span>
          </div>
          <div className="flex rounded-full border border-line bg-card p-1 text-[13px] font-bold" role="group" aria-label="Language">
            {(['uk', 'en'] as const).map((l) => (
              <button key={l} data-testid={`lang-${l}`} aria-pressed={i18n.language === l} onClick={() => setLocale(l)} className={`rounded-full px-3 py-1.5 transition-colors ${i18n.language === l ? 'bg-card2 text-sel shadow-[inset_0_0_0_1px_var(--line-strong)]' : 'text-muted'}`}>
                {l.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
        <h1 className="font-display mt-14 text-[40px] font-semibold leading-[1.05]">{title}</h1>
        <p className="mb-8 mt-3 text-[14px] leading-snug text-muted">{sub}</p>
        {children}
        <p className="mt-8 text-center text-[14px] text-muted">{footer}</p>
        <p className="mt-4 text-center text-[12px]">
          <Link to="/privacy" data-testid="privacy-link" className="text-muted underline-offset-2 active:text-fg lg:hover:text-fg lg:hover:underline">
            {t('privacy.link')}
          </Link>
        </p>
      </div>
    </main>
  )
}

export default function LoginPage() {
  const { t } = useTranslation()
  const login = useLogin()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState('')
  const submit = (e: FormEvent) => {
    e.preventDefault()
    setErr('')
    login.mutate(
      { email: email.trim(), password },
      {
        onSuccess: () => navigate('/', { replace: true }),
        onError: (e) => setErr(e instanceof ApiError && e.status === 401 ? t('auth.invalid') : e instanceof ApiError ? e.detail : t('errors.network')),
      },
    )
  }
  return (
    <AuthFrame
      title={t('auth.loginTitle')}
      sub={t('auth.loginSub')}
      footer={
        <>
          {t('auth.noAccount')}{' '}
          <Link to="/register" data-testid="auth-switch" className="font-bold text-accent">
            {t('auth.register')}
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
        <Field label={t('auth.email')}>
          <TextInput data-testid="auth-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label={t('auth.password')}>
          <TextInput data-testid="auth-password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        {err && (
          <p className="px-1 text-sm font-semibold text-workout" role="alert">
            {err}
          </p>
        )}
        <button data-testid="auth-submit" className="btn-primary flex w-full items-center justify-center gap-2" disabled={login.isPending}>
          {login.isPending && <Spinner />}
          {t('auth.login')}
        </button>
      </form>
      <GoogleButton />
    </AuthFrame>
  )
}

export function RegisterPage() {
  const { t } = useTranslation()
  const register = useRegister()
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState('')
  const submit = (e: FormEvent) => {
    e.preventDefault()
    setErr('')
    if (password.length < 8) return setErr(t('auth.passwordShort'))
    register.mutate(
      { name: name.trim(), email: email.trim(), password },
      {
        onSuccess: () => navigate('/onboarding/key', { replace: true }),
        onError: (e) => setErr(e instanceof ApiError ? (e.status === 409 ? t('auth.exists') : e.detail) : t('errors.network')),
      },
    )
  }
  return (
    <AuthFrame
      title={t('auth.registerTitle')}
      sub={t('auth.registerSub')}
      footer={
        <>
          {t('auth.haveAccount')}{' '}
          <Link to="/login" data-testid="auth-switch" className="font-bold text-accent">
            {t('auth.login')}
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
        <Field label={t('auth.name')}>
          <TextInput data-testid="auth-name" autoComplete="name" required value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label={t('auth.email')}>
          <TextInput data-testid="auth-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label={t('auth.password')}>
          <TextInput data-testid="auth-password" type="password" autoComplete="new-password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        {err && (
          <p className="px-1 text-sm font-semibold text-workout" role="alert">
            {err}
          </p>
        )}
        <button data-testid="auth-submit" className="btn-primary flex w-full items-center justify-center gap-2" disabled={register.isPending}>
          {register.isPending && <Spinner />}
          {t('auth.register')}
        </button>
      </form>
      <GoogleButton />
    </AuthFrame>
  )
}
