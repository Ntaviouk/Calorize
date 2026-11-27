import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { Activity as ActivityIcon, Bike, ChevronRight, Coffee, Dumbbell, Flame, FlaskConical, Flower2, Footprints, Goal, GlassWater, HeartPulse, Info, Milk, Music, Volleyball, PersonStanding, Repeat, Ruler, Undo2, Waves, X, MountainSnow, CircleDot, Droplet, Bell } from 'lucide-react'
import { useActivityTypes, useAddActivity, useAddWater, useDeleteActivity, useDeleteWater, useMeasurements, useNotifPrefs, usePlan, useSaveMeasurement, useSaveNotifPrefs, useWaterDay } from '../../api/hooks'
import { MEASURE_FIELDS, type Diary } from '../../api/types'
import { ProgressBar, Segmented, Spinner, Stepper, TextInput, Toggle } from '../../components/ui'
import { fmtTime } from '../../lib/date'
import { useFeedback } from '../../lib/feedback'
import { Collapsible } from './MealCard'

export function PeptidesCard() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  return (
    <button onClick={() => navigate('/peptides')} className="mb-3.5 flex w-full items-center gap-4 rounded-[28px] border-2 border-dashed border-sel/70 bg-accent/10 px-[18px] py-[18px] text-left">
      <span className="flex h-[42.5px] w-[42.5px] shrink-0 items-center justify-center rounded-full bg-accent/25 text-sel">
        <FlaskConical size={21} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-[16.5px] font-extrabold">{t('nav.peptides')}</span>
        <span className="block text-[13.5px] text-muted">{t('diary.peptidesSub')}</span>
      </span>
      <span className="flex h-[35px] w-[35px] items-center justify-center rounded-full bg-card2 text-muted">
        <ChevronRight size={18} />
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
      right={<span className="shrink-0 rounded-full bg-field px-4 py-2 text-[15px] font-bold">{w.total_ml} {t('common.ml')}</span>}
    >
      <div className="px-[18px] pb-5 pt-3">
        <ProgressBar pct={pct} color="linear-gradient(90deg,#38bdf8,#0ea5e9)" height={10} />
        <p className="mb-4 mt-2 text-right text-[11.5px] text-muted">
          {w.total_ml} / {w.goal_ml} {t('common.ml')}
        </p>
        <div className="grid grid-cols-3 gap-3">
          {portions.slice(0, 3).map((ml, i) => {
            const Icon = PORTION_ICONS[i % 3]
            return (
              <button key={ml} aria-label={`+${ml} ${t('common.ml')}`} disabled={add.isPending} onClick={() => addMl(ml)} className="flex h-[59.5px] items-center justify-center gap-2 rounded-[22px] bg-field text-[16.5px] text-muted active:scale-95">
                <Icon size={16} />
                <span className="text-fg/70">{ml}</span>
                <span className="text-[10.5px]">{t('common.ml')}</span>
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
          <TextInput className="flex-1" inputMode="numeric" placeholder={t('diary.waterCustom')} aria-label={t('diary.waterCustom')} value={custom} suffix={t('common.ml')} onChange={(e) => setCustom(e.target.value)} />
          <button className="btn-ghost" disabled={!parseInt(custom)}>
            {t('common.add')}
          </button>
        </form>
        {logs.length > 0 && (
          <ul className="mt-4 divide-y divide-line" aria-label={t('diary.water')}>
            {logs.map((l, i) => (
              <li key={l.id} className="flex items-center gap-3 py-2.5">
                <span className="w-14 text-muted">{fmtTime(l.logged_at)}</span>
                <span className="flex-1 text-[13.5px] font-semibold">+{l.ml} {t('common.ml')}</span>
                {i === 0 && (
                  <button className="flex items-center gap-1 rounded-full bg-field px-3 py-1.5 text-sm font-semibold text-muted" onClick={() => del.mutate(l.id, { onError: fb.error })}>
                    <Undo2 size={12} /> {t('water.undo')}
                  </button>
                )}
                {i !== 0 && (
                  <button aria-label={t('common.delete')} className="text-muted" onClick={() => del.mutate(l.id, { onError: fb.error })}>
                    <X size={14} />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        <div className="mt-4 flex items-center gap-3 rounded-[22px] bg-field px-4 py-3.5">
          <Bell size={16} className="text-muted" />
          <span className="flex-1 font-semibold">{t('diary.waterReminder')}</span>
          <Toggle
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
  const list = useMeasurements()
  const [vals, setVals] = useState<Record<string, string>>({})
  const [weight, setWeight] = useState('')
  useEffect(() => {
    const m = list.data?.find((x) => x.date === date) ?? null
    const v: Record<string, string> = {}
    for (const f of MEASURE_FIELDS) v[f] = m?.[f] ? String(m[f]) : ''
    setVals(v)
    setWeight(diary.weight_kg ? String(diary.weight_kg) : '')
  }, [list.data, date, diary.weight_kg])
  const num = (s: string) => parseFloat(s.replace(',', '.'))
  const submit = () => {
    const body: Record<string, unknown> = { date }
    if (num(weight) > 0) body.weight_kg = num(weight)
    for (const f of MEASURE_FIELDS) if (num(vals[f]) > 0) body[f] = num(vals[f])
    save.mutate(body, { onSuccess: () => fb.ok(t('measure.saved')), onError: fb.error })
  }
  return (
    <Collapsible id="measurements-card" open={open} onToggle={onToggle} icon={<Ruler size={21} />} title={t('diary.measurements')} sub={t('diary.measurementsSub')}>
      <div className="px-[18px] pb-5 pt-3">
        <div className="grid grid-cols-2 gap-x-4 gap-y-4">
          <label>
            <span className="mb-2 block px-1 text-[13px] font-semibold text-muted">{t('measure.weight')}</span>
            <TextInput inputMode="decimal" value={weight} onChange={(e) => setWeight(e.target.value)} suffix={t('common.kg')} placeholder="0" />
          </label>
          {MEASURE_FIELDS.map((f) => (
            <label key={f}>
              <span className="mb-2 block px-1 text-[13px] font-semibold text-muted">{t(`measure.${f}`)}</span>
              <TextInput inputMode="decimal" value={vals[f] ?? ''} onChange={(e) => setVals((s) => ({ ...s, [f]: e.target.value }))} suffix={t('common.cm')} placeholder="0" />
            </label>
          ))}
        </div>
        <button className="btn-ghost mt-6 flex w-full items-center justify-center gap-2" disabled={save.isPending} onClick={submit}>
          {save.isPending && <Spinner />}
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
                <li key={a.id} className="flex items-center gap-4 py-3">
                  <span className="flex h-[39.5px] w-[39.5px] items-center justify-center rounded-full bg-workout/15 text-workout">
                    <Icon size={18} />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[16px] font-bold">{label(a.activity_type)}</span>
                    <span className="block text-[13px] text-muted">
                      {a.duration_minutes} {t('common.min')} Â· {Math.round(a.kcal_burned)} {t('common.kcal')}
                    </span>
                  </span>
                  <button aria-label={t('common.delete')} className="p-2 text-muted" onClick={() => del.mutate(a.id, { onError: fb.error })}>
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
                <button key={x.key} role="radio" aria-checked={on} onClick={() => setSel(x.key)} className={`flex min-h-[70px] flex-col items-center justify-center gap-2.5 rounded-[22px] px-1 py-3 text-center text-[12px] font-semibold leading-tight transition-colors ${on ? 'bg-workout text-white' : ''}`}>
                  <Icon size={22} />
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
          <div className="w-[175px]">
            <Stepper value={dur} unit={t('common.min')} min={1} max={600} step={5} decimals={0} onChange={setDur} label={t('workout.duration')} />
          </div>
        </div>
        {tab === 'type' && ty && (
          <>
            <div className="mt-4 flex items-center gap-3 rounded-[22px] border border-workout/40 bg-workout/10 px-4 py-4">
              <Flame size={18} className="text-workout" />
              <span className="flex-1 text-[18px] font-extrabold">{t('workout.kcalEstimate', { n: est })}</span>
              <button aria-expanded={info} onClick={() => setInfo(!info)} className="flex items-center gap-1.5 text-[12px] font-semibold text-workout">
                <Info size={14} /> {info ? t('common.hide') : t('common.show')}
              </button>
            </div>
            {info && (
              <div className="anim-fade mt-3 rounded-[22px] border border-workout/30 p-4">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-2 font-mono text-[13.5px]">
                  <Chip className="bg-workout/20 text-workout">{ty.met}</Chip>
                  <span className="text-muted">Ã—</span>
                  <Chip>{kg} {t('common.kg')}</Chip>
                  <span className="text-muted">Ã— 3.5 Ã· 200 Ã—</span>
                  <Chip>{dur ?? 0} {t('common.min')}</Chip>
                  <span className="text-muted">=</span>
                  <Chip className="bg-workout font-bold text-white">{est} {t('common.kcal')}</Chip>
                </div>
                <p className="mt-4 text-[12px] leading-relaxed text-muted">{t('workout.explain', { met: ty.met })}</p>
              </div>
            )}
          </>
        )}
        <TextInput className="mt-4" placeholder={t('common.notes')} aria-label={t('common.notes')} value={notes} onChange={(e) => setNotes(e.target.value)} />
        <button className="mt-4 flex h-[48.5px] w-full items-center justify-center gap-2 rounded-[22px] bg-workout text-[15px] font-bold text-white disabled:opacity-50" disabled={!canSave || add.isPending} onClick={submit}>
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

