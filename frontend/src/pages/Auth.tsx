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

const GIS_H = 40 // height of the "large" GIS button
const BTN_H = 52 // height of our button (same as .btn-primary)

function GoogleLogo() {
  return (
    <svg width="20" height="20" viewBox="0 0 48 48" aria-hidden="true">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  )
}

function GoogleButton() {
  const cfg = useAuthConfig()
  const google = useGoogleLogin()
  const navigate = useNavigate()
  const fb = useFeedback()
  const { t, i18n } = useTranslation()
  const box = useRef<HTMLDivElement>(null)
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const id = cfg.data?.google_client_id
  useEffect(() => {
    if (!id || !box.current) return
    const el = box.current
    const measure = () => setWidth(Math.round(el.clientWidth))
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [id])
  useEffect(() => {
    if (!id || !width) return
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
        // GIS accepts 200..400 px; the wrapper is scaled up to cover the whole custom button.
        g.accounts.id.renderButton(ref.current, { type: 'standard', theme: 'outline', size: 'large', text: 'continue_with', shape: 'rectangular', width: Math.min(Math.max(width, 200), 400), locale: i18n.language })
      })
      .catch(() => undefined)
    return () => {
      dead = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, i18n.language, width])
  if (!id) return null
  const gisW = Math.min(Math.max(width, 200), 400)
  return (
    <>
      <div className="my-6 flex items-center gap-3 text-sm text-muted">
        <span className="h-px flex-1 bg-line" />
        {t('common.or')}
        <span className="h-px flex-1 bg-line" />
      </div>
      <div ref={box} data-testid="google-signin" className="group relative h-13 w-full overflow-hidden rounded-input focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-sel">
        <div aria-hidden="true" className="pointer-events-none flex h-full w-full items-center justify-center gap-3 rounded-input border border-line bg-card text-[14px] font-medium text-fg transition-[background-color,transform] group-hover:bg-card2 group-active:scale-[0.99]">
          <GoogleLogo />
          {t('auth.google')}
        </div>
        <div
          ref={ref}
          aria-label={t('auth.google')}
          className="absolute left-0 top-0 cursor-pointer opacity-0 [color-scheme:light]"
          style={{ width: gisW, height: GIS_H, transformOrigin: 'left top', transform: `scale(${width && gisW ? width / gisW : 1}, ${BTN_H / GIS_H})` }}
        />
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
            <span className="font-display text-[26px] font-medium leading-none">Calorize</span>
          </div>
          <div className="flex rounded-chip border border-line bg-card p-1 text-[13px] font-medium" role="group" aria-label="Language">
            {(['uk', 'en'] as const).map((l) => (
              <button key={l} data-testid={`lang-${l}`} aria-pressed={i18n.language === l} onClick={() => setLocale(l)} className={`rounded-md px-3 py-1.5 transition-colors ${i18n.language === l ? 'bg-card2 text-fg shadow-[inset_0_0_0_1px_var(--line-strong)]' : 'text-muted'}`}>
                {l.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
        <div className="my-auto py-10">
        <h1 className="font-display text-[40px] font-medium leading-[1.05]">{title}</h1>
        <p className="mb-8 mt-3 text-[14px] leading-snug text-muted">{sub}</p>
        {children}
        <p className="mt-8 text-center text-[14px] text-muted">{footer}</p>
        </div>
        <p className="text-center text-[12px]">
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
          <Link to="/register" data-testid="auth-switch" className="font-medium text-accent">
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
          <p className="px-1 text-sm font-medium text-workout" role="alert">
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
          <Link to="/login" data-testid="auth-switch" className="font-medium text-accent">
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
          <p className="px-1 text-sm font-medium text-workout" role="alert">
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
