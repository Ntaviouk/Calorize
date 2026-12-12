import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { api, qs, ApiError } from './client'
import type {
  Activity,
  AiModel,
  AiProvider,
  ActivityType,
  ChatMessage,
  ChatResponse,
  Diary,
  Entry,
  MemoryFact,
  Me,
  Measurement,
  NotifPrefs,
  Peptide,
  Plan,
  Product,
  ProductInput,
  Profile,
  Stats,
  WaterDay,
  WaterLog,
  WeekDay,
  WeightLog,
} from './types'

/* ---------- auth / me ---------- */
export const useAuthConfig = () =>
  useQuery({ queryKey: ['auth-config'], queryFn: () => api.get<{ google_client_id: string | null }>('/auth/config', { silent401: true }), staleTime: Infinity })

export const useMe = () =>
  useQuery({
    queryKey: ['me'],
    queryFn: () => api.get<Me>('/me', { silent401: true }),
    retry: false,
    staleTime: 60_000,
  })

export function useLogin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: { email: string; password: string }) => api.post<Me>('/auth/login', b),
    onSuccess: (me) => qc.setQueryData(['me'], me),
  })
}
export function useRegister() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: { name: string; email: string; password: string }) => api.post<Me>('/auth/register', b),
    onSuccess: (me) => qc.setQueryData(['me'], me),
  })
}
export function useGoogleLogin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (credential: string) => api.post<Me>('/auth/google', { credential }),
    onSuccess: (me) => qc.setQueryData(['me'], me),
  })
}
export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.post<void>('/auth/logout'),
    onSuccess: () => {
      qc.clear()
    },
  })
}
export function usePatchMe() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: Partial<Pick<Me, 'name' | 'email' | 'locale' | 'timezone' | 'ai_provider' | 'ai_model'>>) => api.patch<Me>('/me', b),
    onSuccess: (me) => qc.setQueryData(['me'], me),
  })
}
export const useDeleteMe = () => useMutation({ mutationFn: () => api.del('/me') })
export function useSetApiKey() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: { provider: AiProvider; api_key: string }) => api.put<Me>('/me/api-key', b),
    onSuccess: (me) => qc.setQueryData(['me'], me),
  })
}
export function useDeleteApiKey() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (provider: AiProvider) => api.del<Me>(`/me/api-key?provider=${provider}`),
    onSuccess: (me) => me && qc.setQueryData(['me'], me),
  })
}

export const useAiModels = (provider: AiProvider | null) =>
  useQuery({
    queryKey: ['ai-models', provider],
    queryFn: () => api.get<AiModel[]>(`/ai/models?provider=${provider}`),
    enabled: !!provider,
    staleTime: 5 * 60_000,
    retry: false,
  })

/* ---------- profile / plan ---------- */
export const useProfile = () => useQuery({ queryKey: ['profile'], queryFn: () => api.get<Profile>('/profile') })
export const usePlan = () => useQuery({ queryKey: ['plan'], queryFn: () => api.get<Plan>('/plan'), placeholderData: (p) => p })
export function useSaveProfile() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: Partial<Profile>) => api.put<Profile>('/profile', b),
    onSuccess: (p) => {
      qc.setQueryData(['profile'], p)
      void qc.invalidateQueries({ queryKey: ['plan'] })
      void qc.invalidateQueries({ queryKey: ['me'] })
      void qc.invalidateQueries({ queryKey: ['diary'] })
    },
  })
}
export function useCompleteOnboarding() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.post<Me>('/profile/complete-onboarding'),
    onSuccess: (me) => qc.setQueryData(['me'], me),
  })
}

/* ---------- diary ---------- */
export const useDiary = (date: string) => useQuery({ queryKey: ['diary', date], queryFn: () => api.get<Diary>(`/diary/${date}`) })
export const useWeek = (date: string) => useQuery({ queryKey: ['week', date], queryFn: () => api.get<WeekDay[]>(`/diary/week${qs({ date })}`), placeholderData: (p) => p })

export function invalidateDiary(qc: QueryClient) {
  for (const k of ['diary', 'week', 'stats']) void qc.invalidateQueries({ queryKey: [k] })
}

export function useAddEntry() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: Record<string, unknown>) => api.post<Entry>('/food-entries', b),
    onSuccess: () => invalidateDiary(qc),
  })
}
export function usePatchEntry() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...b }: { id: number; grams?: number; meal?: number; date?: string }) => api.patch<Entry>(`/food-entries/${id}`, b),
    onSuccess: () => invalidateDiary(qc),
  })
}
export function useDeleteEntry() {
  const qc = useQueryClient()
  return useMutation({ mutationFn: (id: number) => api.del(`/food-entries/${id}`), onSuccess: () => invalidateDiary(qc) })
}

/* ---------- products ---------- */
export const useProductSearch = (q: string, enabled = true) =>
  useQuery({
    queryKey: ['products', 'search', q],
    queryFn: () => api.get<Product[]>(`/products/search${qs({ q, limit: 20 })}`),
    enabled: enabled && q.trim().length > 0,
    placeholderData: (p) => p,
  })
export const useMyProducts = () => useQuery({ queryKey: ['products', 'mine'], queryFn: () => api.get<Product[]>('/products/mine') })
export function useCreateProduct() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: ProductInput) => api.post<Product>('/products', b),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['products'] }),
  })
}
export function useUpdateProduct() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...b }: { id: number } & Partial<ProductInput>) => api.patch<Product>(`/products/${id}`, b),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['products'] }),
  })
}
export function useDeleteProduct() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api.del(`/products/${id}`),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['products'] }),
  })
}
// The backend may search the web with the user's AI key (up to ~40 s), so allow a long timeout.
export const fetchBarcode = (code: string) =>
  api.get<Product>(`/products/barcode/${encodeURIComponent(code)}`, { timeoutMs: 60_000 })
export function useProductFromPhoto() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ image, barcode, hint }: { image: Blob; barcode?: string; hint?: string }) => {
      const fd = new FormData()
      fd.append('image', image, 'photo.jpg')
      if (barcode) fd.append('barcode', barcode)
      if (hint) fd.append('hint', hint)
      return api.post<Product>('/products/from-photo', fd)
    },
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['products'] }),
  })
}

/* ---------- water / weight / measurements ---------- */
export const useWaterDay = (date: string) => useQuery({ queryKey: ['water', date], queryFn: () => api.get<WaterDay>(`/water/${date}`) })
export function useAddWater() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: { date: string; ml: number }) => api.post<WaterLog>('/water', b),
    onSuccess: () => {
      invalidateDiary(qc)
      void qc.invalidateQueries({ queryKey: ['water'] })
    },
  })
}
export function useDeleteWater() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api.del(`/water/${id}`),
    onSuccess: () => {
      invalidateDiary(qc)
      void qc.invalidateQueries({ queryKey: ['water'] })
    },
  })
}
export const useWeight = (days = 90) => useQuery({ queryKey: ['weight', days], queryFn: () => api.get<WeightLog[]>(`/weight${qs({ days })}`) })
export function useAddWeight() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: { date: string; kg: number }) => api.post<WeightLog>('/weight', b),
    onSuccess: () => {
      for (const k of ['weight', 'diary', 'stats', 'plan', 'profile']) void qc.invalidateQueries({ queryKey: [k] })
    },
  })
}
export function useDeleteWeight() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (date: string) => api.del(`/weight/${date}`),
    onSuccess: () => {
      for (const k of ['weight', 'diary', 'stats', 'plan', 'profile']) void qc.invalidateQueries({ queryKey: [k] })
    },
  })
}
export const useMeasurements = () => useQuery({ queryKey: ['measurements'], queryFn: () => api.get<Measurement[]>('/measurements') })
export function useSaveMeasurement() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: Record<string, unknown>) => api.post<Measurement>('/measurements', b),
    onSuccess: () => {
      for (const k of ['measurements', 'plan', 'diary', 'weight', 'stats', 'profile']) void qc.invalidateQueries({ queryKey: [k] })
    },
  })
}

/* ---------- activities ---------- */
export const useActivityTypes = () => useQuery({ queryKey: ['activity-types'], queryFn: () => api.get<ActivityType[]>('/activities/types'), staleTime: Infinity })
export function useAddActivity() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: { date: string; activity_type: string; duration_minutes: number; kcal_burned?: number; notes?: string }) => api.post<Activity>('/activities', b),
    onSuccess: () => invalidateDiary(qc),
  })
}
export function useDeleteActivity() {
  const qc = useQueryClient()
  return useMutation({ mutationFn: (id: number) => api.del(`/activities/${id}`), onSuccess: () => invalidateDiary(qc) })
}

/* ---------- peptides ---------- */
export const usePeptides = () => useQuery({ queryKey: ['peptides'], queryFn: () => api.get<Peptide[]>('/peptides') })
export function useAddPeptide() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: { logged_at: string; drug: string; dose_mg: number | null; notes?: string }) => api.post<Peptide>('/peptides', b),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['peptides'] }),
  })
}
export function useDeletePeptide() {
  const qc = useQueryClient()
  return useMutation({ mutationFn: (id: number) => api.del(`/peptides/${id}`), onSuccess: () => void qc.invalidateQueries({ queryKey: ['peptides'] }) })
}

/* ---------- stats ---------- */
export const useStats = (days: number) => useQuery({ queryKey: ['stats', days], queryFn: () => api.get<Stats>(`/stats${qs({ days })}`), placeholderData: (p) => p })

/* ---------- notifications ---------- */
export const useNotifPrefs = () => useQuery({ queryKey: ['notif-prefs'], queryFn: () => api.get<NotifPrefs>('/notifications/preferences') })
export function useSaveNotifPrefs() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: NotifPrefs) => api.put<NotifPrefs>('/notifications/preferences', b),
    onSuccess: (d) => qc.setQueryData(['notif-prefs'], d),
  })
}

/* ---------- memory ---------- */
// Assumed endpoints (not in the contract): GET /api/memory, DELETE /api/memory/{id}
export const useMemory = () => useQuery({ queryKey: ['memory'], queryFn: () => api.get<MemoryFact[]>('/memory') })
export function useDeleteMemory() {
  const qc = useQueryClient()
  return useMutation({ mutationFn: (id: number) => api.del(`/memory/${id}`), onSuccess: () => void qc.invalidateQueries({ queryKey: ['memory'] }) })
}

/* ---------- chat ---------- */
// kept fresh through setQueryData after every send, so there is no need to refetch the history (with images) on each open
export const useChatMessages = () => useQuery({ queryKey: ['chat'], queryFn: () => api.get<ChatMessage[]>('/chat/messages?limit=50'), staleTime: 5 * 60_000, refetchOnWindowFocus: false })
export function useClearChat() {
  const qc = useQueryClient()
  return useMutation({ mutationFn: () => api.del('/chat/messages'), onSuccess: () => qc.setQueryData(['chat'], []) })
}

const CHANGED_KEYS: Record<string, string[]> = {
  diary: ['diary', 'week', 'stats', 'water'],
  water: ['diary', 'water', 'stats'],
  weight: ['diary', 'weight', 'stats', 'plan', 'profile'],
  activities: ['diary', 'stats'],
  products: ['products'],
  memory: ['memory'],
  profile: ['profile', 'plan', 'me', 'diary'],
  measurements: ['measurements', 'plan'],
}
export function applyChanged(qc: QueryClient, changed: string[]) {
  const keys = new Set<string>()
  for (const c of changed) (CHANGED_KEYS[c] ?? [c]).forEach((k) => keys.add(k))
  keys.forEach((k) => void qc.invalidateQueries({ queryKey: [k] }))
}

export async function sendChat(p: { text: string; images?: Blob[]; date: string; meal?: number }): Promise<ChatResponse> {
  const fd = new FormData()
  fd.append('text', p.text)
  fd.append('date', p.date)
  if (p.meal) fd.append('meal', String(p.meal))
  p.images?.forEach((img, i) => fd.append('images', img, (img as File).name || `photo${i + 1}.jpg`))
  return api.post<ChatResponse>('/chat', fd)
}

export { ApiError }
