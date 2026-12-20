import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Check, ChevronLeft, ChevronRight, Info, Leaf, Cuboid, Citrus, Droplets, Wheat } from 'lucide-react'
import type { Diary } from '../../api/types'
import { useWeek } from '../../api/hooks'
import { addDays, todayISO, weekDates, weekStart, weekdayShort, parseISO } from '../../lib/date'
import { ProgressBar } from '../../components/ui'
import { fmtNum, useUnits } from '../../lib/units'

export function WeekStrip({ date, onChange }: { date: string; onChange: (d: string) => void }) {
  const { t, i18n } = useTranslation()
  const { data } = useWeek(weekStart(date))
  const days = weekDates(date)
  const today = todayISO()
  const touch = useRef<number | null>(null)
  const has = new Map((data ?? []).map((d) => [d.date, d.has_entries]))
  return (
    <div data-testid="week-strip" className="mb-3 flex items-center gap-1" onTouchStart={(e) => (touch.current = e.touches[0].clientX)} onTouchEnd={(e) => {
      if (touch.current == null) return
      const dx = e.changedTouches[0].clientX - touch.current
      touch.current = null
      if (Math.abs(dx) > 50) onChange(addDays(date, dx < 0 ? 7 : -7))
    }}>
      <button data-testid="week-prev" aria-label={t('diary.prevWeek')} className="flex h-10 w-6 shrink-0 items-center justify-center text-muted active:text-fg" onClick={() => onChange(addDays(date, -7))}>
        <ChevronLeft size={18} />
      </button>
      <div className="flex min-w-0 flex-1 justify-between" role="tablist">
        {days.map((d) => {
          const sel = d === date
          const num = parseISO(d).getDate()
          return (
            <button key={d} data-testid={`week-day-${d}`} role="tab" aria-selected={sel} aria-label={d} onClick={() => onChange(d)} className={`flex min-w-0 flex-1 flex-col items-center rounded-input py-2.5 transition-colors duration-150 ${sel ? 'bg-card2' : 'active:bg-card'}`}>
              <span className={`text-xs font-medium ${sel ? 'text-fg' : 'text-muted'}`}>{weekdayShort(d, i18n.language)}</span>
              <span className={`font-display mt-1 text-[22px] font-medium leading-none ${d > today ? 'text-muted' : ''}`}>{num}</span>
              <span className={`mt-1.5 h-0.5 w-5 rounded-full ${sel ? 'bg-sel' : has.get(d) ? 'bg-ok' : 'bg-transparent'}`} />
            </button>
          )
        })}
      </div>
      <button data-testid="week-next" aria-label={t('diary.nextWeek')} className="flex h-10 w-6 shrink-0 items-center justify-center text-muted active:text-fg" onClick={() => onChange(addDays(date, 7))}>
        <ChevronRight size={18} />
      </button>
      <button data-testid="week-today" aria-label={t('diary.today')} className={`ml-1 flex h-10 w-10 shrink-0 items-center justify-center rounded-input border border-line bg-card2 ${date === today ? 'text-muted' : 'text-fg'}`} onClick={() => onChange(today)}>
        <Check size={18} />
      </button>
    </div>
  )
}

export function EatenCard({ d }: { d: Diary }) {
  const { t } = useTranslation()
  const u = useUnits()
  const eaten = d.totals.calories
  const left = d.goal.kcal - eaten
  const pct = d.goal.kcal ? (eaten / d.goal.kcal) * 100 : 0
  return (
    <div className="mb-3 rounded-card border border-line bg-card p-5">
      <div className="flex items-end justify-between">
        <div>
          <span data-testid="eaten-kcal" className="font-display text-[52px] font-medium leading-none">{u.e(eaten)}</span>
          <span className="eyebrow ml-2">{t('diary.eaten')}</span>
        </div>
        <div className="text-right">
          <span data-testid="left-kcal" className={`font-display text-[40px] font-medium leading-none ${left < 0 ? 'text-workout' : ''}`}>{u.e(Math.abs(left))}</span>
          <span className="eyebrow ml-2">{left < 0 ? t('diary.over') : t('diary.left')}</span>
        </div>
      </div>
      <ProgressBar pct={pct} className="mt-4" height={12} color={pct > 100 ? 'var(--workout)' : undefined} />
      <p className="mt-3 text-right text-[13px] tabular-nums text-muted">
        {u.e(d.goal.kcal)} {u.eLabel}
      </p>
    </div>
  )
}

function MacroCard({ label, value, goal, color, info }: { label: string; value: number; goal: number; color: string; info: string }) {
  const [open, setOpen] = useState(false)
  const { t } = useTranslation()
  return (
    <div className="relative min-w-0 flex-1 rounded-card border border-line bg-card p-4">
      <div className="flex items-center justify-between">
        <span className="eyebrow">{label}</span>
        <button aria-label={t('common.what')} aria-expanded={open} onClick={() => setOpen(!open)} className="text-muted active:text-fg">
          <Info size={18} />
        </button>
      </div>
      <p className="mt-1.5 truncate">
        <span className="font-display text-[28px] font-medium">
          {Math.round(value)}
        </span>
        <span className="ml-1 text-[13px] text-muted">/{Math.round(goal)}</span>
      </p>
      <ProgressBar pct={goal ? (value / goal) * 100 : 0} color={color} height={6} className="mt-2" />
      {open && (
        <div className="anim-fade absolute left-0 right-0 top-full z-20 mt-2 w-[167px] rounded-input border border-line2 bg-card2 p-3 text-xs leading-snug text-muted shadow-[0_10px_30px_rgba(0,0,0,0.35)]" role="tooltip" onClick={() => setOpen(false)}>
          {info}
        </div>
      )}
    </div>
  )
}

export function Macros({ d }: { d: Diary }) {
  const { t } = useTranslation()
  return (
    <div className="mb-3 flex gap-3">
      <MacroCard label={t('diary.prot')} value={d.totals.proteins} goal={d.goal.protein} color="var(--protein)" info={t('diary.protInfo')} />
      <MacroCard label={t('diary.fat')} value={d.totals.fats} goal={d.goal.fat} color="var(--fat)" info={t('diary.fatInfo')} />
      <MacroCard label={t('diary.carb')} value={d.totals.carbohydrates} goal={d.goal.carb} color="var(--carb)" info={t('diary.carbInfo')} />
    </div>
  )
}

export function NutrientChips({ d }: { d: Diary }) {
  const { t } = useTranslation()
  const items = [
    { icon: Leaf, label: t('diary.fiber'), v: d.totals.fiber, unit: t('common.g') },
    { icon: Citrus, label: t('diary.sugar'), v: d.totals.sugar, unit: t('common.g') },
    { icon: Cuboid, label: t('diary.addedSugar'), v: d.totals.added_sugar, unit: t('common.g') },
    { icon: Wheat, label: t('diary.sodium'), v: d.totals.sodium, unit: t('common.mg') },
    { icon: Droplets, label: t('diary.satFat'), v: d.totals.saturated_fat, unit: t('common.g') },
  ]
  return (
    <div className="no-scrollbar -mx-4 mb-3 flex gap-5 overflow-x-auto px-4" aria-label="nutrients">
      {items.map(({ icon: Icon, label, v, unit }) => (
        <div key={label} title={label} className="flex h-9 shrink-0 items-center gap-2 text-fg" aria-label={`${label}: ${fmtNum(v)} ${unit}`}>
          <Icon size={18} className="text-muted" />
          <span className="text-[13px] font-medium tabular-nums">{fmtNum(v)}</span>
          <span className="-ml-0.5 text-xs text-muted">{unit}</span>
        </div>
      ))}
    </div>
  )
}
