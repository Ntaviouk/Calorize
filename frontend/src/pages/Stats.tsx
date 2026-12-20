import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useStats } from '../api/hooks'
import { Card, PageTitle, Segmented, Skeleton } from '../components/ui'
import { fmtNum, useUnits } from '../lib/units'

const MUTED = 'var(--muted)'
const GRID = 'var(--line-strong)'
const CURSOR = { fill: 'var(--line)' }
const TICK = { fill: MUTED, fontSize: 12 }

/** Round axis ticks (1, 2, 2.5, 5 x 10^n) covering [min, max]. */
function niceScale(min: number, max: number, count = 4): { ticks: number[]; domain: [number, number] } {
  const span = Math.max(max - min, 1e-6)
  const raw = span / count
  const mag = 10 ** Math.floor(Math.log10(raw))
  const step = ([1, 2, 2.5, 5, 10].find((m) => m * mag >= raw) ?? 10) * mag
  const lo = Math.floor(min / step) * step
  const hi = Math.ceil(max / step) * step
  const ticks: number[] = []
  for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Math.round(v * 1000) / 1000)
  return { ticks, domain: [ticks[0], ticks[ticks.length - 1]] }
}

function short(d: string) {
  return d.slice(8) + '.' + d.slice(5, 7)
}

function ChartCard({ title, children, empty, height = 220, className = '' }: { title: string; children: React.ReactNode; empty?: boolean; height?: number; className?: string }) {
  const { t } = useTranslation()
  return (
    <Card className={`p-5 ${className}`}>
      <h2 className="font-display mb-4 text-[24px] font-medium leading-tight">{title}</h2>
      <div style={{ height }}>{empty ? <p className="flex h-full items-center justify-center text-muted">{t('stats.noData')}</p> : children}</div>
    </Card>
  )
}

const tooltipStyle = { background: 'var(--card2)', border: '1px solid var(--line-strong)', borderRadius: 12, color: 'var(--fg)', fontSize: 13 }

export default function StatsPage() {
  const { t } = useTranslation()
  const [days, setDays] = useState<'7' | '30' | '90'>('30')
  const { data, isLoading } = useStats(parseInt(days))
  const u = useUnits()
  const rows = (data?.days ?? []).map((d) => ({ ...d, label: short(d.date) }))
  const logged = rows.filter((r) => r.calories > 0)
  const weight = (data?.weight ?? []).map((w) => ({ label: short(w.date), kg: u.w(w.kg) }))
  const a = data?.averages
  const kcalScale = niceScale(0, Math.max(...rows.map((r) => r.calories), data?.goal_kcal ?? 0, 1), 4)
  const kgs = weight.map((w) => w.kg)
  const kgScale = niceScale(Math.min(...kgs, Infinity) - 0.5, Math.max(...kgs, -Infinity) + 0.5, 4)
  const waterScale = niceScale(0, Math.max(...rows.map((r) => r.water_ml), 1), 4)
  return (
    <div>
      <PageTitle>{t('stats.title')}</PageTitle>
      <div className="mb-3">
        <Segmented value={days} onChange={setDays} options={(['7', '30', '90'] as const).map((n) => ({ value: n, label: t('stats.days', { n }) }))} />
      </div>
      {isLoading && <Skeleton className="h-[320px]" />}
      {data && (
        <div className="space-y-3">
          <ChartCard title={t('stats.calories')} empty={logged.length === 0} height={320}>
            <ResponsiveContainer>
              <BarChart data={rows} margin={{ top: 8, right: 4, left: -16, bottom: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="label" tick={TICK} tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={18} />
                <YAxis tick={TICK} tickLine={false} axisLine={false} ticks={kcalScale.ticks} domain={kcalScale.domain} tickFormatter={(v) => String(u.e(Number(v)))} />
                <Tooltip contentStyle={tooltipStyle} cursor={CURSOR} formatter={(v) => [`${u.e(Number(v))} ${u.eLabel}`, t('common.kcal')]} />
                <ReferenceLine y={data.goal_kcal} stroke="var(--sel)" strokeWidth={1.5} label={{ value: t('stats.goal'), fill: 'var(--fg)', fontSize: 12, position: 'insideTopLeft' }} />
                <Bar dataKey="calories" fill="var(--accent)" radius={[3, 3, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </ChartCard>

          <Card className="p-4">
            <h2 className="mb-3 px-1 text-sm font-medium text-muted">{t('stats.macros')}</h2>
            <div className="grid grid-cols-4 gap-3">
              {[
                [t('common.kcal'), a ? u.e(a.calories) : 0],
                [t('diary.prot'), a ? fmtNum(a.proteins, 0) : 0],
                [t('diary.fat'), a ? fmtNum(a.fats, 0) : 0],
                [t('diary.carb'), a ? fmtNum(a.carbohydrates, 0) : 0],
              ].map(([l, v]) => (
                <div key={l as string} className="rounded-chip bg-field px-3 py-2.5">
                  <div className="font-display text-[26px] font-medium leading-none tabular-nums">{v}</div>
                  <div className="mt-1 text-xs text-muted">{l}</div>
                </div>
              ))}
            </div>
          </Card>

          <div className="space-y-3 lg:grid lg:grid-cols-2 lg:gap-3 lg:space-y-0">
            <ChartCard title={`${t('stats.weight')}, ${u.wLabel}`} empty={weight.length < 1}>
              <ResponsiveContainer>
                <LineChart data={weight} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="label" tick={TICK} tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={24} />
                  <YAxis tick={TICK} tickLine={false} axisLine={false} ticks={kgScale.ticks} domain={kgScale.domain} />
                  <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`${v} ${u.wLabel}`, t('stats.weight')]} />
                  <Line type="monotone" dataKey="kg" stroke="var(--fg)" strokeWidth={2} dot={{ r: 3, fill: 'var(--fg)', strokeWidth: 0 }} activeDot={{ r: 5 }} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </ChartCard>

            <ChartCard title={`${t('stats.water')}, ${t('common.ml')}`} empty={rows.every((r) => r.water_ml === 0)}>
              <ResponsiveContainer>
                <BarChart data={rows} margin={{ top: 8, right: 4, left: -12, bottom: 0 }}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="label" tick={TICK} tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={18} />
                  <YAxis tick={TICK} tickLine={false} axisLine={false} ticks={waterScale.ticks} domain={waterScale.domain} />
                  <Tooltip contentStyle={tooltipStyle} cursor={CURSOR} formatter={(v) => [`${v} ${t('common.ml')}`, t('stats.water')]} />
                  <Bar dataKey="water_ml" fill="var(--water)" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>
          </div>
        </div>
      )}
    </div>
  )
}
