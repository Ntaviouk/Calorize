import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { useTranslation } from 'react-i18next'
import { useDiary } from '../api/hooks'
import { Skeleton } from '../components/ui'
import { EatenCard, Macros, NutrientChips, WeekStrip } from '../features/diary/Top'
import { MealCard } from '../features/diary/MealCard'
import { MeasurementsCard, PeptidesCard, WaterCard, WorkoutsCard } from '../features/diary/Cards'
import { todayISO } from '../lib/date'
import { ApiError } from '../api/client'

type Section = 'm1' | 'm2' | 'm3' | 'm4' | 'water' | 'meas' | 'work'

export default function DiaryPage() {
  const { t } = useTranslation()
  const [sp, setSp] = useSearchParams()
  const date = sp.get('d') || todayISO()
  const setDate = (d: string) => {
    const next = new URLSearchParams(sp)
    if (d === todayISO()) next.delete('d')
    else next.set('d', d)
    next.delete('meal')
    next.delete('open')
    setSp(next, { replace: true })
  }
  const diary = useDiary(date)
  const [open, setOpen] = useState<Set<Section>>(new Set())
  const toggle = (s: Section) =>
    setOpen((o) => {
      const n = new Set(o)
      if (n.has(s)) n.delete(s)
      else n.add(s)
      return n
    })

  // deep links: ?meal=2 expands a meal, ?open=measurements expands that card
  const mealParam = sp.get('meal')
  const openParam = sp.get('open')
  const ready = !!diary.data
  useEffect(() => {
    if (!ready) return
    let target: Section | null = null
    if (mealParam && /^[1-4]$/.test(mealParam)) target = `m${mealParam}` as Section
    else if (openParam === 'measurements') target = 'meas'
    else if (openParam === 'water') target = 'water'
    else if (openParam === 'workouts') target = 'work'
    if (!target) return
    setOpen((o) => new Set(o).add(target!))
    const id = target.startsWith('m') && target.length === 2 ? `meal-${target[1]}` : target === 'meas' ? 'measurements-card' : target === 'water' ? 'water-card' : 'workouts-card'
    setTimeout(() => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 120)
  }, [ready, mealParam, openParam])

  const d = diary.data
  return (
    <div>
      <WeekStrip date={date} onChange={setDate} />
      {diary.isLoading && (
        <div className="space-y-3">
          <Skeleton className="h-[114px]" />
          <Skeleton className="h-[68.5px]" />
          <Skeleton className="h-[68.5px]" />
          <Skeleton className="h-[68.5px]" />
        </div>
      )}
      {diary.isError && (
        <div className="rounded-3xl bg-card p-6 text-center">
          <p className="mb-4 text-muted">{diary.error instanceof ApiError ? diary.error.detail : t('common.offline')}</p>
          <button className="btn-primary" onClick={() => void diary.refetch()}>
            {t('common.retry')}
          </button>
        </div>
      )}
      {d && (
        <>
          <EatenCard d={d} />
          <Macros d={d} />
          <NutrientChips d={d} />
          <div className="lg:grid lg:grid-cols-2 lg:items-start lg:gap-x-4">
            {([1, 2, 3, 4] as const).map((m) => (
              <MealCard key={m} meal={m} entries={d.meals[String(m) as '1']} date={date} open={open.has(`m${m}` as Section)} onToggle={() => toggle(`m${m}` as Section)} />
            ))}
          </div>
          <PeptidesCard />
          <WaterCard diary={d} date={date} open={open.has('water')} onToggle={() => toggle('water')} />
          <MeasurementsCard diary={d} date={date} open={open.has('meas')} onToggle={() => toggle('meas')} />
          <WorkoutsCard diary={d} date={date} open={open.has('work')} onToggle={() => toggle('work')} />
        </>
      )}
    </div>
  )
}
