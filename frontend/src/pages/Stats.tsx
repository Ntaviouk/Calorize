import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useStats } from '../api/hooks'
import { Card, PageTitle, Segmented, Skeleton } from '../components/ui'
import { fmtNum, useUnits } from '../lib/units'

const MUTED = 'var(--muted)'
const GRID = 'var(--line-strong)'
const CURSOR = { fill: 'var(--line)' }

function short(d: string) {
  return d.slice(8) + '.' + d.slice(5, 7)
}

function ChartCard({ title, children, empty }: { title: string; children: React.ReactNode; empty?: boolean }) {
  const { t } = useTranslation()
  return (
    <Card className="mb-4 p-5">
      <h2 className="font-display mb-4 text-[24px] font-semibold leading-tight">{title}</h2>
      <div className="h-[220px]">{empty ? <p className="flex h-full items-center justify-center text-muted">{t('stats.noData')}</p> : children}</div>
    </Card>
  )
}

const tooltipStyle = { background: 'var(--card2)', border: '1px solid var(--line-strong)', borderRadius: 14, color: 'var(--fg)', fontSize: 13 }

export default function StatsPage() {
  const { t } = useTranslation()
  const [days, setDays] = useState<'7' | '30' | '90'>('30')
  const { data, isLoading } = useStats(parseInt(days))
  const u = useUnits()
  const rows = (data?.days ?? []).map((d) => ({ ...d, label: short(d.date) }))
  const logged = rows.filter((r) => r.calories > 0)
  const weight = (data?.weight ?? []).map((w) => ({ label: short(w.date), kg: u.w(w.kg) }))
  const a = data?.averages
  return (
    <div>
      <PageTitle>{t('stats.title')}</PageTitle>
      <div className="mb-5">
        <Segmented value={days} onChange={setDays} options={(['7', '30', '90'] as const).map((n) => ({ value: n, label: t('stats.days', { n }) }))} />
      </div>
      {isLoading && <Skeleton className="h-[280px]" />}
      {data && (
        <>
          <ChartCard title={t('stats.calories')} empty={logged.length === 0}>
            <ResponsiveContainer>
              <BarChart data={rows} margin={{ top: 8, right: 4, left: -18, bottom: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="label" tick={{ fill: MUTED, fontSize: 11 }} tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={18} />
                <YAxis tick={{ fill: MUTED, fontSize: 11 }} tickLine={false} axisLine={false} domain={[0, (max: number) => Math.max(max, data.goal_kcal)]} />
                <Tooltip contentStyle={tooltipStyle} cursor={CURSOR} formatter={(v) => [`${u.e(Number(v))} ${u.eLabel}`, t('common.kcal')]} />
                <ReferenceLine y={data.goal_kcal} stroke="var(--sel)" strokeDasharray="5 4" label={{ value: t('stats.goal'), fill: 'var(--sel)', fontSize: 11, position: 'insideTopRight' }} />
                <Bar dataKey="calories" fill="var(--accent)" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </ChartCard>

          <Card className="mb-4 p-5">
            <h2 className="font-display mb-4 text-[24px] font-semibold leading-tight">{t('stats.macros')}</h2>
            <div className="grid grid-cols-4 gap-2 text-center">
              {[
                [t('common.kcal'), a ? u.e(a.calories) : 0, 'var(--fg)'],
                [t('diary.prot'), a ? fmtNum(a.proteins, 0) : 0, 'var(--protein)'],
                [t('diary.fat'), a ? fmtNum(a.fats, 0) : 0, 'var(--fat)'],
                [t('diary.carb'), a ? fmtNum(a.carbohydrates, 0) : 0, 'var(--carb)'],
              ].map(([l, v, c]) => (
                <div key={l as string} className="rounded-input border border-line bg-field py-3">
                  <div className="font-display text-[26px] font-semibold leading-none" style={{ color: c as string }}>
                    {v}
                  </div>
                  <div className="eyebrow mt-1.5">{l}</div>
                </div>
              ))}
            </div>
          </Card>

          <div className="lg:grid lg:grid-cols-2 lg:gap-x-4">
          <ChartCard title={`${t('stats.weight')}, ${u.wLabel}`} empty={weight.length < 1}>
            <ResponsiveContainer>
              <LineChart data={weight} margin={{ top: 8, right: 8, left: -14, bottom: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="label" tick={{ fill: MUTED, fontSize: 11 }} tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={24} />
                <YAxis tick={{ fill: MUTED, fontSize: 11 }} tickLine={false} axisLine={false} domain={['dataMin - 1', 'dataMax + 1']} />
                <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`${v} ${u.wLabel}`, t('stats.weight')]} />
                <Line type="monotone" dataKey="kg" stroke="var(--protein)" strokeWidth={2.5} dot={{ r: 3, fill: 'var(--protein)', strokeWidth: 0 }} activeDot={{ r: 5 }} />
              </LineChart>
            </ResponsiveContainer>
          </ChartCard>

          <ChartCard title={`${t('stats.water')}, ${t('common.ml')}`} empty={rows.every((r) => r.water_ml === 0)}>
            <ResponsiveContainer>
              <BarChart data={rows} margin={{ top: 8, right: 4, left: -14, bottom: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="label" tick={{ fill: MUTED, fontSize: 11 }} tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={18} />
                <YAxis tick={{ fill: MUTED, fontSize: 11 }} tickLine={false} axisLine={false} />
                <Tooltip contentStyle={tooltipStyle} cursor={CURSOR} formatter={(v) => [`${v} ${t('common.ml')}`, t('stats.water')]} />
                <Bar dataKey="water_ml" fill="var(--water)" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </ChartCard>
          </div>
        </>
      )}
    </div>
  )
}
