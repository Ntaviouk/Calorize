export class ApiError extends Error {
  status: number
  detail: string
  body: unknown
  constructor(status: number, detail: string, body?: unknown) {
    super(detail)
    this.status = status
    this.detail = detail
    this.body = body
  }
}

type Handler = (e: ApiError) => void
let on401: Handler | null = null
let onNoKey: Handler | null = null
export function setApiHandlers(h: { unauthorized?: Handler; noKey?: Handler }) {
  on401 = h.unauthorized ?? null
  onNoKey = h.noKey ?? null
}

async function parseError(res: Response): Promise<ApiError> {
  let detail = res.statusText || 'error'
  let body: unknown
  try {
    const j = await res.json()
    body = j
    if (typeof j?.detail === 'string') detail = j.detail
    else if (Array.isArray(j?.detail)) detail = j.detail.map((d: { msg?: string }) => d.msg).join('; ')
  } catch {
    /* not json */
  }
  return new ApiError(res.status, detail, body)
}

export async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  opts: { silent401?: boolean; timeoutMs?: number } = {},
): Promise<T> {
  const init: RequestInit = { method, credentials: 'include', headers: {} }
  if (body instanceof FormData) {
    init.body = body
  } else if (body !== undefined) {
    ;(init.headers as Record<string, string>)['Content-Type'] = 'application/json'
    init.body = JSON.stringify(body)
  }
  if (opts.timeoutMs) init.signal = AbortSignal.timeout(opts.timeoutMs)
  const res = await fetch('/api' + path, init)
  if (!res.ok) {
    const err = await parseError(res)
    if (res.status === 401 && !opts.silent401) on401?.(err)
    if (err.detail === 'no_api_key' || err.detail === 'no_model') onNoKey?.(err)
    throw err
  }
  if (res.status === 204) return undefined as T
  // file downloads (the JSON export is an attachment) must stay a Blob, not be parsed
  if ((res.headers.get('content-disposition') || '').includes('attachment')) return (await res.blob()) as T
  const ct = res.headers.get('content-type') || ''
  if (!ct.includes('json')) return (await res.blob()) as T
  return (await res.json()) as T
}

export const api = {
  get: <T>(p: string, opts?: { silent401?: boolean; timeoutMs?: number }) => request<T>('GET', p, undefined, opts),
  post: <T>(p: string, b?: unknown) => request<T>('POST', p, b ?? {}),
  put: <T>(p: string, b?: unknown) => request<T>('PUT', p, b ?? {}),
  patch: <T>(p: string, b?: unknown) => request<T>('PATCH', p, b ?? {}),
  del: <T = void>(p: string) => request<T>('DELETE', p),
}

export function qs(params: Record<string, string | number | undefined | null>): string {
  const u = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== '') u.set(k, String(v))
  const s = u.toString()
  return s ? '?' + s : ''
}
