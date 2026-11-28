import { Suspense, lazy, useEffect } from 'react'
import { NavLink, Outlet, useLocation, useNavigate, useSearchParams } from 'react-router'
import { useTranslation } from 'react-i18next'
import { ArrowLeft, BarChart3, Bookmark, FlaskConical, Box, Moon, Settings, Sparkles, Sun, X, Menu, LogOut, User } from 'lucide-react'
import { useState } from 'react'
import { useLogout } from '../api/hooks'
import { usePrefs, currentTheme } from '../lib/theme'
import { AppUiProvider, useAppUi } from '../features/AppUi'
import { Composer } from '../features/Composer'
import { AntoniaSheet } from '../features/antonia/Chat'
const ScannerHost = lazy(() => import('../features/scanner/ScannerHost').then((m) => ({ default: m.ScannerHost })))
import { Logo } from './Logo'
import { todayISO } from '../lib/date'
import { closeOverlaysThen, closeTopOverlay, useOverlay } from '../lib/overlay'

const COMPOSER_PATHS = ['/', '/stats', '/products', '/peptides', '/profile', '/chat']

function GlassBtn({ children, label, onClick, to, active, testId }: { children: React.ReactNode; label: string; onClick?: () => void; to?: string; active?: boolean; testId?: string }) {
  const navigate = useNavigate()
  return (
    <button
      aria-label={label}
      data-testid={testId}
      onClick={() => (to ? closeOverlaysThen(() => navigate(to)) : onClick?.())}
      className={`pointer-events-auto flex h-[48px] w-[48px] items-center justify-center rounded-input border bg-glass backdrop-blur-md transition-[transform,border-color] active:scale-95 ${active ? 'border-sel/60 text-sel' : 'border-line'}`}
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
    <div className="pointer-events-none fixed inset-x-0 top-0 z-[56] flex justify-center">
      <div className="flex w-full max-w-[480px] items-center gap-2.5 px-3.5" style={{ paddingTop: 'calc(env(safe-area-inset-top) + 10px)' }}>
        {!isHome && (
          <GlassBtn
            testId="nav-back"
            label={t('common.back')}
            onClick={() => {
              // with a sheet open, Back dismisses the sheet (like the browser Back button)
              if (closeTopOverlay()) return
              if (window.history.state && window.history.state.idx > 0) navigate(-1)
              else navigate(loc.pathname.startsWith('/profile/') ? '/profile' : '/')
            }}
          >
            <ArrowLeft size={22} />
          </GlassBtn>
        )}
        <GlassBtn testId="nav-home" label={t('common.home')} to="/">
          <Logo size={30} />
        </GlassBtn>
        <GlassBtn testId="nav-settings" label={t('common.settings')} to="/profile" active={loc.pathname.startsWith('/profile')}>
          <Settings size={22} />
        </GlassBtn>
        <div className="flex-1" />
        <GlassBtn testId="nav-menu" label={t('common.menu')} onClick={toggleDrawer}>
          {drawerOpen ? <X size={22} /> : <Menu size={22} />}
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
  useOverlay(open, onClose)
  if (!open) return null
  const link = (to: string, icon: React.ReactNode, label: string) => (
    <NavLink
      key={to}
      to={to}
      data-testid={`drawer-link-${to}`}
      end={to === '/'}
      onClick={(e) => {
        e.preventDefault()
        closeOverlaysThen(() => navigate(to))
        onClose()
      }}
      className={({ isActive }) => `relative flex items-center gap-4 rounded-input px-3 py-3.5 text-[18px] transition-colors ${isActive ? 'bg-card2 text-fg before:absolute before:bottom-3 before:left-0 before:top-3 before:w-[2px] before:rounded-full before:bg-sel' : 'text-fg/90 active:bg-card2'}`}
    >
      {({ isActive }) => (
        <>
          <span className={isActive ? 'text-sel' : 'text-muted'}>{icon}</span>
          {label}
        </>
      )}
    </NavLink>
  )
  const head = (s: string) => <p className="eyebrow mb-1 mt-7 px-3">{s}</p>
  return (
    <div className="fixed inset-0 z-[55] flex justify-center">
      <div className="anim-fade absolute inset-0 bg-overlay" onClick={onClose} />
      <div className="pointer-events-none relative h-full w-full max-w-[480px]">
        <nav data-testid="drawer" aria-label={t('common.menu')} className="anim-drawer pointer-events-auto absolute bottom-0 right-0 top-0 w-[76%] overflow-y-auto overscroll-contain rounded-bl-[28px] border-l border-line bg-card px-4 pb-10" style={{ paddingTop: 'calc(env(safe-area-inset-top) + 76px)' }}>
          {head(t('nav.appearance'))}
          <button
            data-testid="drawer-theme"
            className="flex w-full items-center gap-4 rounded-input px-3 py-3.5 text-[18px] active:bg-card2"
            onClick={() => {
              changeTheme(theme === 'dark' ? 'light' : 'dark')
              force((n) => n + 1)
            }}
          >
            <span className="text-muted">{theme === 'dark' ? <Moon size={22} /> : <Sun size={22} />}</span>
            <span className="flex-1 text-left">{t('nav.theme')}</span>
            <span className="text-[14px] text-muted">{theme === 'dark' ? t('nav.themeDark') : t('nav.themeLight')}</span>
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
            data-testid="drawer-logout"
            className="flex w-full items-center gap-4 rounded-input px-3 py-3.5 text-[18px] text-fg/90 active:bg-card2"
            onClick={() =>
              logout.mutate(undefined, {
                onSettled: () => closeOverlaysThen(() => navigate('/login')),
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
  useEffect(() => setDrawer(false), [loc.pathname])
  const date = loc.pathname === '/' ? sp.get('d') || todayISO() : todayISO()
  const showComposer = COMPOSER_PATHS.includes(loc.pathname)
  const { attachment } = useAppUi()
  const composerSpace = attachment ? 190 : 120
  return (
    <div className="page-bg min-h-dvh">
      <TopBar drawerOpen={drawer} toggleDrawer={() => setDrawer((d) => !d)} />
      <main className="mx-auto w-full max-w-[480px] px-3.5" style={{ paddingTop: 'calc(env(safe-area-inset-top) + 84px)', paddingBottom: showComposer ? `calc(env(safe-area-inset-bottom) + ${composerSpace}px)` : 'calc(env(safe-area-inset-bottom) + 40px)' }}>
        <Outlet />
      </main>
      <Drawer open={drawer} onClose={() => setDrawer(false)} />
      <AntoniaSheet />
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

