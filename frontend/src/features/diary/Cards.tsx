import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { Activity as ActivityIcon, Bike, ChevronRight, Coffee, Dumbbell, Flame, FlaskConical, Flower2, Footprints, Goal, GlassWater, HeartPulse, Info, Milk, Music, Volleyball, PersonStanding, Repeat, Ruler, Undo2, Waves, X, MountainSnow, CircleDot, Droplet, Bell } from 'lucide-react'
import { useActivityTypes, useAddActivity, useAddWater, useDeleteActivity, useDeleteWater, useDeleteWeight, useMeasurements, useNotifPrefs, usePlan, useSaveMeasurement, useSaveNotifPrefs, useWaterDay } from '../../api/hooks'
import { MEASURE_FIELDS, type Diary } from '../../api/types'
import { ProgressBar, Segmented, Spinner, Stepper, TextInput, Toggle } from '../../components/ui'
import { fmtTime } from '../../lib/date'
import { useFeedback } from '../../lib/feedback'
import { Collapsible } from './MealCard'

export function PeptidesCard() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  return (
    <button onClick={() => navigate('/peptides')} className="mb-3 flex w-full items-center gap-4 rounded-card border border-dashed border-sel/50 bg-card px-[18px] py-4 text-left transition-colors active:bg-card2">
      <span className="flex h-[42px] w-[42px] shrink-0 items-center justify-center rounded-full border border-sel/30 bg-field text-sel">
        <FlaskConical size={21} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-[16px] font-bold">{t('nav.peptides')}</span>
        <span className="block text-[13px] text-muted">{t('diary.peptidesSub')}</span>
      </span>
      <span className="flex h-[32px] w-[32px] items-center justify-center rounded-full text-muted">
        <ChevronRight size={17} />
      </span>
    </button>
  )
}

/* ---------- water ---------- */
const PORTION_ICONS = [Coffee, GlassWater, Milk]

export function WaterCard({ diary, date, open, onToggle }: { diary: Diary; date: string; open: boolean; onToggle: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const fb = useFeedback()
  const add = useAddWater()
  const del = useDeleteWater()
  const day = useWaterDay(date)
  const prefs = useNotifPrefs()
  const savePrefs = useSaveNotifPrefs()
  const [custom, setCustom] = useState('')
  const w = diary.water
  const pct = w.goal_ml ? Math.round((w.total_ml / w.goal_ml) * 100) : 0
  const logs = day.data?.logs ?? []
  const addMl = (ml: number) => ml > 0 && add.mutate({ date, ml }, { onError: fb.error })
  const portions = w.portions?.length ? w.portions : [250, 500, 1000]
  return (
    <Collapsible
      id="water-card"
      open={open}
      onToggle={onToggle}
      icon={<Droplet size={21} />}
      title={t('diary.water')}
      sub={t('diary.waterPct', { n: pct })}
      right={<span data-testid="water-total" className="shrink-0 rounded-full border border-line bg-field px-3.5 py-1.5 text-[14px] font-bold tabular-nums">{w.total_ml} {t('common.ml')}</span>}
    >
      <div className="px-[18px] pb-5 pt-3">
        <ProgressBar pct={pct} color="linear-gradient(90deg, color-mix(in srgb, var(--water) 55%, var(--bg)), var(--water))" height={10} />
        <p className="mb-4 mt-2 text-right text-[12px] tabular-nums text-muted">
          {w.total_ml} / {w.goal_ml} {t('common.ml')}
        </p>
        <div className="grid grid-cols-3 gap-3">
          {portions.slice(0, 3).map((ml, i) => {
            const Icon = PORTION_ICONS[i % 3]
            return (
              <button key={ml} data-testid={`water-add-${ml}`} aria-label={`+${ml} ${t('common.ml')}`} disabled={add.isPending} onClick={() => addMl(ml)} className="flex h-[56px] items-center justify-center gap-2 rounded-input border border-line bg-field text-[16px] text-muted transition-transform active:scale-95 disabled:opacity-50">
                <Icon size={16} />
                <span className="text-fg/70">{ml}</span>
                <span className="text-[11px]">{t('common.ml')}</span>
              </button>
            )
          })}
        </div>
        <form
          className="mt-3 flex gap-3"
          onSubmit={(e) => {
            e.preventDefault()
            addMl(parseInt(custom))
            setCustom('')
          }}
        >
          <TextInput data-testid="water-custom" className="min-w-0 flex-1" inputMode="numeric" placeholder={t('diary.waterCustom')} aria-label={t('diary.waterCustom')} value={custom} suffix={t('common.ml')} onChange={(e) => setCustom(e.target.value)} />
          <button data-testid="water-custom-add" className="btn-ghost shrink-0 !px-5" disabled={!parseInt(custom)}>
            {t('common.add')}
          </button>
        </form>
        {logs.length > 0 && (
          <ul className="mt-4 divide-y divide-line" aria-label={t('diary.water')}>
            {logs.map((l, i) => (
              <li key={l.id} data-testid="water-log" className="flex items-center gap-3 py-2.5">
                <span className="w-14 text-[13px] tabular-nums text-muted">{fmtTime(l.logged_at)}</span>
                <span className="flex-1 text-[13.5px] font-semibold">+{l.ml} {t('common.ml')}</span>
                {i === logs.length - 1 && (
                  <button data-testid="water-undo" className="flex items-center gap-1 rounded-full border border-line bg-field px-3 py-1.5 text-[13px] font-semibold text-muted transition-colors active:text-fg" onClick={() => del.mutate(l.id, { onError: fb.error })}>
                    <Undo2 size={12} /> {t('water.undo')}
                  </button>
                )}
                {i !== logs.length - 1 && (
                  <button data-testid="water-delete" aria-label={t('common.delete')} className="p-1 text-muted transition-colors active:text-workout" onClick={() => del.mutate(l.id, { onError: fb.error })}>
                    <X size={14} />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        <div className="mt-4 flex items-center gap-3 rounded-input border border-line bg-field px-4 py-3.5">
          <Bell size={16} className="text-sel" />
          <span className="flex-1 text-[14px] font-semibold">{t('diary.waterReminder')}</span>
          <Toggle
            testId="water-reminder-toggle"
            label={t('diary.waterReminder')}
            checked={!!prefs.data?.water_enabled}
            onChange={(v) => {
              const p = prefs.data ?? { water_enabled: false, interval_minutes: 90, start_hour: 9, end_hour: 21 }
              savePrefs.mutate({ ...p, water_enabled: v }, { onError: fb.error })
              if (v && typeof Notification !== 'undefined' && Notification.permission !== 'granted') navigate('/profile/notifications')
            }}
          />
        </div>
      </div>
    </Collapsible>
  )
}

/* ---------- measurements ---------- */
export function MeasurementsCard({ diary, date, open, onToggle }: { diary: Diary; date: string; open: boolean; onToggle: () => void }) {
  const { t } = useTranslation()
  const fb = useFeedback()
  const save = useSaveMeasurement()
  const delWeight = useDeleteWeight()
  const list = useMeasurements()
  const [vals, setVals] = useState<Record<string, string>>({})
  const [weight, setWeight] = useState('')
  const [clearFields, setClearFields] = useState<Set<string>>(new Set())
  // Do not overwrite what the user is typing when a background refetch lands; re-sync on date change or after saving.
  const dirty = useRef(false)
  const syncedDate = useRef(date)
  useEffect(() => {
    if (dirty.current && syncedDate.current === date) return
    syncedDate.current = date
    dirty.current = false
    const m = list.data?.find((x) => x.date === date) ?? null
    const v: Record<string, string> = {}
    for (const f of MEASURE_FIELDS) v[f] = m?.[f] ? String(m[f]) : ''
    setVals(v)
    setWeight(diary.weight_kg ? String(diary.weight_kg) : '')
    setClearFields(new Set())
  }, [list.data, date, diary.weight_kg])
  const num = (s: string) => parseFloat(s.replace(',', '.'))
  const submit = async () => {
    const body: Record<string, unknown> = { date }
    const invalid = (s: string) => s.trim() !== '' && !(num(s) > 0)
    if (invalid(weight) || MEASURE_FIELDS.some((f) => invalid(vals[f] ?? ''))) {
      fb.err(t('measure.invalid'))
      return
    }
    if (num(weight) > 0) body.weight_kg = num(weight)
    for (const f of MEASURE_FIELDS) if (num(vals[f]) > 0) body[f] = num(vals[f])
    if (clearFields.size) body.clear_fields = [...clearFields]
    try {
      await save.mutateAsync(body)
      if (!weight.trim() && diary.weight_kg) await delWeight.mutateAsync(date)
      dirty.current = false
      fb.ok(t('measure.saved'))
    } catch (e) {
      fb.error(e)
    }
  }
  return (
    <Collapsible id="measurements-card" open={open} onToggle={onToggle} icon={<Ruler size={21} />} title={t('diary.measurements')} sub={t('diary.measurementsSub')}>
      <div className="px-[18px] pb-5 pt-3">
        <div className="grid grid-cols-2 gap-x-4 gap-y-4">
          <label>
            <span className="mb-2 block px-1 text-[12px] font-semibold text-muted">{t('measure.weight')}</span>
            <TextInput data-testid="measure-weight" inputMode="decimal" value={weight} onChange={(e) => { dirty.current = true; setWeight(e.target.value) }} suffix={t('common.kg')} placeholder="0" />
          </label>
          {MEASURE_FIELDS.map((f) => (
            <label key={f}>
              <span className="mb-2 block px-1 text-[12px] font-semibold text-muted">{t(`measure.${f}`)}</span>
              <TextInput data-testid={`measure-${f}`} inputMode="decimal" value={vals[f] ?? ''} onChange={(e) => {
                const value = e.target.value
                dirty.current = true
                setVals((s) => ({ ...s, [f]: value }))
                const existing = list.data?.find((m) => m.date === date)
                setClearFields((current) => {
                  const next = new Set(current)
                  if (!value.trim() && existing?.[f] != null) next.add(f)
                  else next.delete(f)
                  return next
                })
              }} suffix={t('common.cm')} placeholder="0" />
            </label>
          ))}
        </div>
        <button data-testid="measure-save" className="btn-ghost mt-6 flex w-full items-center justify-center gap-2" disabled={save.isPending || delWeight.isPending} onClick={() => void submit()}>
          {(save.isPending || delWeight.isPending) && <Spinner />}
          {t('common.save')}
        </button>
      </div>
    </Collapsible>
  )
}

/* ---------- workouts ---------- */
const ICONS: Record<string, typeof Flame> = {
  walking: Footprints,
  running: ActivityIcon,
  gym: Dumbbell,
  hiit: Flame,
  basketball: Volleyball,
  cycling: Bike,
  stationary_bike: Bike,
  yoga: Flower2,
  skiing: MountainSnow,
  swimming: Waves,
  stretching: PersonStanding,
  jump_rope: Repeat,
  dancing: Music,
  tennis: CircleDot,
  football: Goal,
  health_workout: HeartPulse,
}

export function WorkoutsCard({ diary, date, open, onToggle }: { diary: Diary; date: string; open: boolean; onToggle: () => void }) {
  const { t, i18n } = useTranslation()
  const fb = useFeedback()
  const types = useActivityTypes()
  const add = useAddActivity()
  const del = useDeleteActivity()
  const { data: plan } = usePlan()
  const [tab, setTab] = useState<'type' | 'manual'>('type')
  const [sel, setSel] = useState<string | null>(null)
  const [dur, setDur] = useState<number | null>(30)
  const [info, setInfo] = useState(true)
  const [notes, setNotes] = useState('')
  const [mName, setMName] = useState('')
  const [mKcal, setMKcal] = useState('')
  const label = (k: string) => {
    const ty = types.data?.find((x) => x.key === k)
    return ty ? (i18n.language === 'en' ? ty.label_en : ty.label_uk) : k
  }
  const kg = diary.weight_kg ?? plan?.current_weight_kg ?? 70
  const ty = types.data?.find((x) => x.key === sel)
  const est = ty && dur ? Math.round((ty.met * kg * 3.5) / 200 * dur) : 0
  const reset = () => {
    setSel(null)
    setNotes('')
    setMName('')
    setMKcal('')
  }
  const canSave = (dur ?? 0) > 0 && (tab === 'type' ? !!ty : mName.trim().length > 0 && parseInt(mKcal) > 0)
  const submit = () => {
    const body = tab === 'type' ? { date, activity_type: sel!, duration_minutes: dur!, notes: notes || undefined } : { date, activity_type: mName.trim(), duration_minutes: dur!, kcal_burned: parseInt(mKcal), notes: notes || undefined }
    add.mutate(body, { onSuccess: () => { fb.ok(t('workout.saved')); reset() }, onError: fb.error })
  }
  const burned = diary.burned_kcal
  return (
    <Collapsible
      id="workouts-card"
      accent="red"
      open={open}
      onToggle={onToggle}
      icon={<Dumbbell size={21} />}
      title={t('diary.workouts')}
      sub={burned > 0 ? t('workout.burned', { n: Math.round(burned) }) : t('diary.workoutsSub')}
    >
      <div className="px-[18px] pb-5 pt-2">
        {diary.activities.length > 0 && (
          <ul className="mb-4 divide-y divide-line">
            {diary.activities.map((a) => {
              const Icon = ICONS[a.activity_type] ?? ActivityIcon
              return (
                <li key={a.id} data-testid="workout-row" className="flex items-center gap-4 py-3">
                  <span className="flex h-[40px] w-[40px] items-center justify-center rounded-full bg-workout/15 text-workout">
                    <Icon size={18} />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[16px] font-bold">{label(a.activity_type)}</span>
                    <span className="block text-[13px] tabular-nums text-muted">
                      {a.duration_minutes} {t('common.min')} · {Math.round(a.kcal_burned)} {t('common.kcal')}
                    </span>
                  </span>
                  <button data-testid="workout-delete" aria-label={t('common.delete')} className="p-2 text-muted transition-colors active:text-workout" onClick={() => del.mutate(a.id, { onError: fb.error })}>
                    <X size={16} />
                  </button>
                </li>
              )
            })}
          </ul>
        )}
        <Segmented value={tab} onChange={setTab} options={[{ value: 'type', label: t('workout.byActivity') }, { value: 'manual', label: t('workout.manual') }]} />
        {tab === 'type' ? (
          <div className="mt-4 grid grid-cols-3 gap-x-2 gap-y-2" role="radiogroup" aria-label={t('workout.pick')}>
            {types.data?.map((x) => {
              const Icon = ICONS[x.key] ?? ActivityIcon
              const on = sel === x.key
              return (
                <button key={x.key} data-testid={`workout-type-${x.key}`} role="radio" aria-checked={on} onClick={() => setSel(x.key)} className={`flex min-h-[70px] flex-col items-center justify-center gap-2.5 rounded-input border px-1 py-3 text-center text-[12px] font-semibold leading-tight transition-colors ${on ? 'border-workout/60 bg-workout/15 text-fg' : 'border-transparent text-muted active:bg-field'}`}>
                  <Icon size={21} className={on ? 'text-workout' : ''} />
                  {i18n.language === 'en' ? x.label_en : x.label_uk}
                </button>
              )
            })}
          </div>
        ) : (
          <div className="mt-4 space-y-3">
            <TextInput placeholder={t('workout.manualType')} aria-label={t('workout.manualType')} value={mName} onChange={(e) => setMName(e.target.value)} />
            <TextInput inputMode="numeric" placeholder={t('workout.manualKcal')} aria-label={t('workout.manualKcal')} value={mKcal} suffix={t('common.kcal')} onChange={(e) => setMKcal(e.target.value)} />
          </div>
        )}
        <div className="mt-5 flex items-center gap-3 px-1">
          <span className="flex-1 text-[14.5px] text-muted">{t('workout.duration')}</span>
          <div className="w-[220px]">
            <Stepper testId="workout-duration" value={dur} unit={t('common.min')} min={1} max={600} step={5} decimals={0} onChange={setDur} label={t('workout.duration')} />
          </div>
        </div>
        {tab === 'type' && ty && (
          <>
            <div className="mt-4 flex items-center gap-3 rounded-input border border-workout/30 bg-workout/10 px-4 py-4">
              <Flame size={18} className="text-workout" />
              <span data-testid="workout-estimate" className="font-display flex-1 text-[22px] font-semibold">{t('workout.kcalEstimate', { n: est })}</span>
              <button aria-expanded={info} onClick={() => setInfo(!info)} className="flex items-center gap-1.5 text-[12px] font-semibold text-workout">
                <Info size={14} /> {info ? t('common.hide') : t('common.show')}
              </button>
            </div>
            {info && (
              <div className="anim-fade mt-3 rounded-input border border-workout/30 p-4">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-2 font-mono text-[13.5px]">
                  <Chip className="bg-workout/20 text-workout">{ty.met}</Chip>
                  <span className="text-muted">×</span>
                  <Chip>{kg} {t('common.kg')}</Chip>
                  <span className="text-muted">× 3.5 ÷ 200 ×</span>
                  <Chip>{dur ?? 0} {t('common.min')}</Chip>
                  <span className="text-muted">=</span>
                  <Chip className="bg-workout font-bold text-[#fbf4ec]">{est} {t('common.kcal')}</Chip>
                </div>
                <p className="mt-4 text-[12px] leading-relaxed text-muted">{t('workout.explain', { met: ty.met })}</p>
              </div>
            )}
          </>
        )}
        <TextInput className="mt-4" placeholder={t('common.notes')} aria-label={t('common.notes')} value={notes} onChange={(e) => setNotes(e.target.value)} />
        <button data-testid="workout-save" className="btn-danger mt-4 flex w-full items-center justify-center gap-2 text-[15px] disabled:opacity-50" disabled={!canSave || add.isPending} onClick={submit}>
          {add.isPending && <Spinner />}
          {t('workout.save')}
        </button>
      </div>
    </Collapsible>
  )
}

function Chip({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return <span className={`rounded-lg bg-field px-2.5 py-1 ${className}`}>{children}</span>
}

