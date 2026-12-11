import { lazy, Suspense, useEffect } from 'react'
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation, useNavigate } from 'react-router'
import { QueryClient, QueryClientProvider, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { ApiError, setApiHandlers } from './api/client'
import { useMe } from './api/hooks'
import { FeedbackProvider, useFeedback } from './lib/feedback'
import { usePrefs } from './lib/theme'
import { useRouteSeo } from './lib/seo'
import { closeOverlaysThen } from './lib/overlay'
import { Shell } from './components/Shell'
import { Logo } from './components/Logo'
import { Skeleton } from './components/ui'
import LoginPage, { RegisterPage } from './pages/Auth'
import DiaryPage from './pages/Diary'
import PrivacyPage from './pages/Privacy'

const OnboardingKey = lazy(() => import('./pages/Onboarding').then((m) => ({ default: m.OnboardingKey })))
const OnboardingProfile = lazy(() => import('./pages/Onboarding').then((m) => ({ default: m.OnboardingProfile })))
const OnboardingGoal = lazy(() => import('./pages/Onboarding').then((m) => ({ default: m.OnboardingGoal })))
const OnboardingPlan = lazy(() => import('./pages/Onboarding').then((m) => ({ default: m.OnboardingPlan })))
const StatsPage = lazy(() => import('./pages/Stats'))
const ProductsPage = lazy(() => import('./pages/Products'))
const PeptidesPage = lazy(() => import('./pages/Peptides'))
const ProfilePage = lazy(() => import('./pages/Profile'))
const GoalsPage = lazy(() => import('./pages/Goals'))
const MemoryPage = lazy(() => import('./pages/ProfileSubpages').then((m) => ({ default: m.MemoryPage })))
const NotificationsPage = lazy(() => import('./pages/ProfileSubpages').then((m) => ({ default: m.NotificationsPage })))
const ApiKeyPage = lazy(() => import('./pages/ProfileSubpages').then((m) => ({ default: m.ApiKeyPage })))
const DataPage = lazy(() => import('./pages/ProfileSubpages').then((m) => ({ default: m.DataPage })))
const ChatPage = lazy(() => import('./pages/ChatPage'))

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: (n, e) => !(e instanceof ApiError && e.status < 500) && n < 2,
      refetchOnWindowFocus: false,
      staleTime: 15_000,
    },
  },
})

function ApiGuards() {
  useRouteSeo()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const fb = useFeedback()
  const { t } = useTranslation()
  useEffect(() => {
    let asking = false
    setApiHandlers({
      unauthorized: () => {
        qc.removeQueries({ queryKey: ['me'] })
        if (!/^\/(login|register)/.test(window.location.pathname)) navigate('/login', { replace: true })
      },
      noKey: async () => {
        if (asking) return
        asking = true
        const ok = await fb.confirm(t('errors.no_api_key'), { okLabel: t('key.addKey') })
        asking = false
        if (ok) closeOverlaysThen(() => navigate('/profile/api-key'))
      },
    })
    return () => setApiHandlers({})
  }, [navigate, qc, fb, t])
  return null
}

function Splash() {
  return (
    <div className="flex min-h-dvh items-center justify-center">
      <div className="animate-pulse">
        <Logo size={84} tile />
      </div>
    </div>
  )
}

export function Fallback() {
  return (
    <div className="space-y-4 pt-4">
      <Skeleton className="h-10 w-2/3" />
      <Skeleton className="h-32" />
      <Skeleton className="h-32" />
    </div>
  )
}

const ONB = ['/onboarding/key', '/onboarding/profile', '/onboarding/goal', '/onboarding/plan']

function Guard() {
  const me = useMe()
  const loc = useLocation()
  usePrefs()
  if (me.isLoading) return <Splash />
  if (me.isError || !me.data) {
    if (me.error instanceof ApiError && me.error.status !== 401) {
      return (
        <div className="flex min-h-dvh flex-col items-center justify-center gap-4 p-6 text-center">
          <Logo size={64} tile />
          <p className="text-muted">{me.error.detail}</p>
          <button className="btn-primary" onClick={() => void me.refetch()}>
            ↻
          </button>
        </div>
      )
    }
    if (!(me.error instanceof ApiError) && me.isError) {
      return (
        <div className="flex min-h-dvh flex-col items-center justify-center gap-4 p-6 text-center">
          <Logo size={64} tile />
          <p className="text-muted">Cannot reach the server</p>
          <button className="btn-primary" onClick={() => void me.refetch()}>
            ↻
          </button>
        </div>
      )
    }
    return <Navigate to="/login" replace state={{ from: loc.pathname }} />
  }
  const o = me.data.onboarding
  const first = !o.has_api_key ? 0 : !o.has_profile ? 1 : !o.has_goal ? 2 : 3
  const here = ONB.indexOf(loc.pathname)
  if (!o.onboarded) {
    if (here === -1 || here > first) return <Navigate to={ONB[first]} replace />
  } else if (here !== -1) {
    return <Navigate to="/" replace />
  }
  return <Outlet />
}

function PublicOnly() {
  const me = useMe()
  if (me.isLoading) return <Splash />
  if (me.data) return <Navigate to="/" replace />
  return <Outlet />
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <FeedbackProvider>
        <BrowserRouter>
          <ApiGuards />
          <Suspense fallback={<Splash />}>
            <Routes>
              <Route path="/privacy" element={<PrivacyPage />} />
              <Route element={<PublicOnly />}>
                <Route path="/login" element={<LoginPage />} />
                <Route path="/register" element={<RegisterPage />} />
              </Route>
              <Route element={<Guard />}>
                <Route path="/onboarding/key" element={<OnboardingKey />} />
                <Route path="/onboarding/profile" element={<OnboardingProfile />} />
                <Route path="/onboarding/goal" element={<OnboardingGoal />} />
                <Route path="/onboarding/plan" element={<OnboardingPlan />} />
                <Route element={<Shell />}>
                  <Route path="/" element={<DiaryPage />} />
                  <Route path="/stats" element={<StatsPage />} />
                  <Route path="/products" element={<ProductsPage />} />
                  <Route path="/peptides" element={<PeptidesPage />} />
                  <Route path="/profile" element={<ProfilePage />} />
                  <Route path="/profile/goals" element={<GoalsPage />} />
                  <Route path="/profile/memory" element={<MemoryPage />} />
                  <Route path="/profile/notifications" element={<NotificationsPage />} />
                  <Route path="/profile/api-key" element={<ApiKeyPage />} />
                  <Route path="/profile/data" element={<DataPage />} />
                  <Route path="/chat" element={<ChatPage />} />
                </Route>
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </BrowserRouter>
      </FeedbackProvider>
    </QueryClientProvider>
  )
}

