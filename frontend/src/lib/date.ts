const pad = (n: number) => String(n).padStart(2, '0')

export function toISO(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}
export function todayISO(): string {
  return toISO(new Date())
}
export function parseISO(s: string): Date {
  const [y, m, d] = s.split('-').map(Number)
  return new Date(y, (m || 1) - 1, d || 1)
}
export function addDays(s: string, n: number): string {
  const d = parseISO(s)
  d.setDate(d.getDate() + n)
  return toISO(d)
}
export function weekStart(s: string): string {
  const d = parseISO(s)
  const dow = (d.getDay() + 6) % 7
  d.setDate(d.getDate() - dow)
  return toISO(d)
}
export function weekDates(s: string): string[] {
  const st = weekStart(s)
  return Array.from({ length: 7 }, (_, i) => addDays(st, i))
}
export function guessMeal(date = new Date()): 1 | 2 | 3 | 4 {
  const h = date.getHours()
  if (h < 11) return 1
  if (h < 16) return 2
  if (h < 21) return 3
  return 4
}
export function fmtDate(s: string, locale: string, opts: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'long', year: 'numeric' }): string {
  return new Intl.DateTimeFormat(locale === 'uk' ? 'uk-UA' : 'en-US', opts).format(parseISO(s.slice(0, 10)))
}
export function fmtTime(iso: string): string {
  const d = new Date(iso.endsWith('Z') || /[+-]\d\d:\d\d$/.test(iso) ? iso : iso + 'Z')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`
}
export function weekdayShort(s: string, locale: string): string {
  return new Intl.DateTimeFormat(locale === 'uk' ? 'uk-UA' : 'en-US', { weekday: 'short' }).format(parseISO(s)).replace('.', '').replace(/^./, (c) => c.toUpperCase())
}
