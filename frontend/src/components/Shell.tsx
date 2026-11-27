import { Suspense, lazy, useEffect } from 'react'
import { NavLink, Outlet, useLocation, useNavigate, useSearchParams } from 'react-router'
import { useTranslation } from 'react-i18next'
import { ArrowLeft, BarChart3, Bookmark, FlaskConical, Box, Moon, Settings, Sparkles, Sun, X, Menu, LogOut, User } from 'lucide-react'
import { useState } from 'react'
import { useLogout } from '../api/hooks'
import { usePrefs, currentTheme } from '../lib/theme'
import { AppUiProvider } from '../features/AppUi'
import { Composer } from '../features/Composer'
import { MiraSheet } from '../features/mira/Chat'
const ScannerHost = lazy(() => import('../features/scanner/ScannerHost').then((m) => ({ default: m.ScannerHost })))
import { Logo } from './Logo'
import { todayISO } from '../lib/date'
import { useAppUi } from '../features/AppUi'

const COMPOSER_PATHS = ['/', '/stats', '/products', '/peptides', '/profile', '/chat']

function GlassBtn({ children, label, onClick, to, active }: { children: React.ReactNode; label: string; onClick?: () => void; to?: string; active?: boolean }) {
  const navigate = useNavigate()
  return (
    <button
      aria-label={label}
      onClick={() => (to ? navigate(to) : onClick?.())}
      className={`flex h-[50px] w-[50px] items-center justify-center rounded-[18px] border border-line bg-glass backdrop-blur-xl shadow-[0_2px_14px_rgba(0,0,0,.25)] active:scale-95 ${active ? 'ring-1 ring-accent/50' : ''}`}
    >
      {children}
    </button>
  )
}

function TopBar({ drawerOpen, toggleDrawer }: { drawerOpen: boolean; toggleDrawer: () => void }) {
  const { t } = useTranslation()
  const loc = useLocation()
  const navigate = useNavigate()
  const isHome = loc.pathname === '/'
  return (
    <div className="fixed inset-x-0 top-0 z-[56] flex justify-center">
      <div className="flex w-full max-w-[480px] items-center gap-2.5 px-3.5" style={{ paddingTop: 'calc(env(safe-area-inset-top) + 10px)' }}>
        {!isHome && (
          <GlassBtn
            label={t('common.back')}
            onClick={() => {
              if (window.history.state && window.history.state.idx > 0) navigate(-1)
              else navigate(loc.pathname.startsWith('/profile/') ? '/profile' : '/')
            }}
          >
            <ArrowLeft size={24} />
          </GlassBtn>
        )}
        <GlassBtn label={t('common.home')} to="/">
          <Logo size={32} />
        </GlassBtn>
        <GlassBtn label={t('common.settings')} to="/profile" active={loc.pathname.startsWith('/profile')}>
          <Settings size={24} />
        </GlassBtn>
        <div className="flex-1" />
        <GlassBtn label={t('common.menu')} onClick={toggleDrawer}>
          {drawerOpen ? <X size={26} /> : <Menu size={26} />}
        </GlassBtn>
      </div>
    </div>
  )
}

function Drawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const logout = useLogout()
  const { changeTheme } = usePrefs()
  const theme = currentTheme()
  const [, force] = useState(0)
  if (!open) return null
  const link = (to: string, icon: React.ReactNode, label: string) => (
    <NavLink key={to} to={to} end={to === '/'} onClick={onClose} className={({ isActive }) => `flex items-center gap-4 rounded-2xl px-3 py-3.5 text-[20px] ${isActive ? 'text-accent' : ''}`}>
      <span className="text-muted">{icon}</span>
      {label}
    </NavLink>
  )
  const head = (s: string) => <p className="mb-1 mt-7 px-3 text-[13px] font-bold tracking-[0.2em] text-muted">{s}</p>
  return (
    <div className="fixed inset-0 z-[55] flex justify-center">
      <div className="anim-fade absolute inset-0 bg-black/50 backdrop-blur-sm" onClick={onClose} />
      <div className="pointer-events-none relative h-full w-full max-w-[480px]">
        <nav aria-label={t('common.menu')} className="anim-drawer pointer-events-auto absolute bottom-0 right-0 top-0 w-[76%] overflow-y-auto rounded-bl-[36px] border-l border-line bg-card px-4 pb-10" style={{ paddingTop: 'calc(env(safe-area-inset-top) + 76px)' }}>
          {head(t('nav.appearance'))}
          <button
            className="flex w-full items-center gap-4 rounded-2xl px-3 py-3.5 text-[20px]"
            onClick={() => {
              changeTheme(theme === 'dark' ? 'light' : 'dark')
              force((n) => n + 1)
            }}
          >
            <span className="text-muted">{theme === 'dark' ? <Moon size={22} /> : <Sun size={22} />}</span>
            <span className="flex-1 text-left">{t('nav.theme')}</span>
            <span className="text-[16px] text-muted">{theme === 'dark' ? t('nav.themeDark') : t('nav.themeLight')}</span>
          </button>
          {head(t('nav.tracking'))}
          {link('/', <Bookmark size={22} />, t('nav.diary'))}
          {link('/chat', <Sparkles size={22} />, t('nav.ai'))}
          {link('/stats', <BarChart3 size={22} />, t('nav.stats'))}
          {head(t('nav.catalog'))}
          {link('/products', <Box size={22} />, t('nav.products'))}
          {link('/peptides', <FlaskConical size={22} />, t('nav.peptides'))}
          <div className="my-5 h-px bg-line" />
          {link('/profile', <User size={22} />, t('nav.profile'))}
          <button
            className="flex w-full items-center gap-4 rounded-2xl px-3 py-3.5 text-[20px]"
            onClick={() =>
              logout.mutate(undefined, {
                onSettled: () => {
                  onClose()
                  navigate('/login')
                },
              })
            }
          >
            <span className="text-muted">
              <LogOut size={22} />
            </span>
            {t('nav.logout')}
          </button>
        </nav>
      </div>
    </div>
  )
}

function ShellInner() {
  const loc = useLocation()
  const [sp] = useSearchParams()
  const [drawer, setDrawer] = useState(false)
  const { sheetOpen } = useAppUi()
  useEffect(() => setDrawer(false), [loc.pathname])
  const date = loc.pathname === '/' ? sp.get('d') || todayISO() : todayISO()
  const showComposer = COMPOSER_PATHS.includes(loc.pathname)
  useEffect(() => {
    if (!sheetOpen) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prev
    }
  }, [sheetOpen])
  return (
    <div className="page-bg min-h-dvh">
      <TopBar drawerOpen={drawer} toggleDrawer={() => setDrawer((d) => !d)} />
      <main className="mx-auto w-full max-w-[480px] px-3.5" style={{ paddingTop: 'calc(env(safe-area-inset-top) + 84px)', paddingBottom: showComposer ? 'calc(env(safe-area-inset-bottom) + 120px)' : 'calc(env(safe-area-inset-bottom) + 40px)' }}>
        <Outlet />
      </main>
      <Drawer open={drawer} onClose={() => setDrawer(false)} />
      <MiraSheet />
      {showComposer && <Composer date={date} />}
      <Suspense fallback={null}><ScannerHost date={date} /></Suspense>
    </div>
  )
}

export function Shell() {
  const loc = useLocation()
  return (
    <AppUiProvider isChatPage={loc.pathname === '/chat'}>
      <ShellInner />
    </AppUiProvider>
  )
}

