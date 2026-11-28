import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { useTranslation } from 'react-i18next'
import { Activity, Check, ChevronUp, Dumbbell, Droplet, Equal, Feather, FlaskConical, Flame, Footprints, Gauge, IdCard, Pencil, Ruler, Sofa, Target, TrendingDown, TrendingUp, Zap, Sparkles } from 'lucide-react'
import { usePlan, useProfile, useSaveProfile } from '../../api/hooks'
import type { Goal, Pace, Profile } from '../../api/types'
import { Card, Explain, ProgressBar, SectionHead, Select, Skeleton, Stepper, TextInput } from '../../components/ui'
import { useFeedback } from '../../lib/feedback'
import { fmtNum, useUnits } from '../../lib/units'
import { fmtDate } from '../../lib/date'

/** Debounced autosave of partial profile patches. */
export function useAutosave() {
  const save = useSaveProfile()
  const fb = useFeedback()
  const pending = useRef<Partial<Profile>>({})
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const flush = () => {
    const body = pending.current
    pending.current = {}
    timer.current = null
    if (Object.keys(body).length) save.mutate(body, { onError: fb.error })
  }
  useEffect(() => () => void (timer.current && flush()), []) // eslint-disable-line
  const fn = (patch: Partial<Profile>, delay = 450) => {
    pending.current = { ...pending.current, ...patch }
    if (timer.current) clearTimeout(timer.current)
    if (delay === 0) flush()
    else timer.current = setTimeout(flush, delay)
  }
  /** Immediately sends anything queued and resolves when the server has answered. */
  fn.flushAsync = async () => {
    if (timer.current) clearTimeout(timer.current)
    timer.current = null
    const body = pending.current
    pending.current = {}
    if (Object.keys(body).length) await save.mutateAsync(body)
    else if (save.isPending) await new Promise((r) => setTimeout(r, 400))
  }
  return fn
}

const GOALS: { key: Goal; icon: typeof TrendingDown; label: string }[] = [
  { key: 'lose', icon: TrendingDown, label: 'goals.lose' },
  { key: 'maintain', icon: Equal, label: 'goals.maintain' },
  { key: 'gain', icon: TrendingUp, label: 'goals.gain' },
  { key: 'muscle', icon: Dumbbell, label: 'goals.muscle' },
]

export function GoalTiles({ autosave }: { autosave: (p: Partial<Profile>, d?: number) => void }) {
  const { t } = useTranslation()
  const { data: p } = useProfile()
  const [local, setLocal] = useState<Goal | null>(null)
  const cur = local ?? p?.goal ?? null
  return (
    <div className="grid grid-cols-4 gap-2.5" role="radiogroup" aria-label={t('goals.direction')}>
      {GOALS.map(({ key, icon: Icon, label }) => {
        const on = cur === key
        return (
          <button
            key={key}
            data-testid={`goal-${key}`}
            role="radio"
            aria-checked={on}
            onClick={() => {
              setLocal(key)
              autosave({ goal: key, is_maintaining: key === 'maintain', is_recomposing: key === 'muscle' }, 0)
            }}
            className="choice flex h-[96px] flex-col items-center justify-center gap-3 rounded-card px-1 text-center text-[13px] font-bold leading-tight"
          >
            <Icon size={22} className={on ? 'text-sel' : 'text-muted'} />
            {t(label)}
          </button>
        )
      })}
    </div>
  )
}

export function WeightSteppers({ autosave }: { autosave: (p: Partial<Profile>, d?: number) => void }) {
  const { t } = useTranslation()
  const { data: p } = useProfile()
  const u = useUnits()
  const [cur, setCur] = useState<number | null>(null)
  const [tgt, setTgt] = useState<number | null>(null)
  const curKg = cur ?? p?.current_weight_kg ?? null
  const tgtKg = tgt ?? p?.target_kg ?? null
  const diff = curKg != null && tgtKg != null ? Math.round((curKg - tgtKg) * 10) / 10 : null
  return (
    <>
      <Card className="mb-3 p-5">
        <p className="mb-3 px-1 text-[13px] text-muted">{t('goals.now')}</p>
        <Stepper testId="current-weight" label={t('goals.now')} value={curKg != null ? u.w(curKg) : null} unit={u.wLabel} step={0.1} min={20} max={400} onChange={(v) => setCur(u.toKg(v))} onCommit={(v) => autosave({ current_weight_kg: u.toKg(v) })} />
      </Card>
      <Card className="p-5">
        <p className="mb-3 px-1 text-[13px] text-muted">{t('goals.target')}</p>
        <Stepper testId="target-weight" label={t('goals.target')} value={tgtKg != null ? u.w(tgtKg) : null} unit={u.wLabel} step={0.5} min={20} max={400} onChange={(v) => setTgt(u.toKg(v))} onCommit={(v) => autosave({ target_kg: u.toKg(v) })} />
      </Card>
      {diff != null && (
        <p className="mt-4 px-1 text-[13px] font-semibold text-sel">{diff > 0 ? t('goals.diffLess', { n: fmtNum(u.w(Math.abs(diff))) }) : diff < 0 ? t('goals.diffMore', { n: fmtNum(u.w(Math.abs(diff))) }) : t('goals.diffSame')}</p>
      )}
    </>
  )
}

const PACE_META: Record<Pace, { icon: typeof Feather; title: string; desc: string }> = {
  calm: { icon: Feather, title: 'goals.calm', desc: 'goals.calmDesc' },
  confident: { icon: Gauge, title: 'goals.confident', desc: 'goals.confidentDesc' },
  fast: { icon: Zap, title: 'goals.fast', desc: 'goals.fastDesc' },
}

export function PaceCards({ autosave }: { autosave: (p: Partial<Profile>, d?: number) => void }) {
  const { t } = useTranslation()
  const { data: p } = useProfile()
  const { data: plan } = usePlan()
  const [local, setLocal] = useState<Pace | null>(null)
  const cur = local ?? p?.pace ?? null
  const sign = p?.goal === 'gain' ? '+' : '−'
  const opts: { key: Pace; kcal: number; kg_per_month: number }[] = plan?.pace_options?.length
    ? plan.pace_options
    : [
        { key: 'calm', kcal: 300, kg_per_month: 0.9 },
        { key: 'confident', kcal: 400, kg_per_month: 1.2 },
        { key: 'fast', kcal: 550, kg_per_month: 1.7 },
      ]
  return (
    <>
      <SectionHead icon={<Gauge size={18} />} title={t('goals.pace')} right={<Explain label={t('common.what')}>{t('goals.paceWhat')}</Explain>} sub={t('goals.paceSub')} />
      <div className="space-y-3">
        {opts.map((o) => {
          const m = PACE_META[o.key]
          const Icon = m.icon
          const on = cur === o.key
          return (
            <button
              key={o.key}
              data-testid={`pace-${o.key}`}
              role="radio"
              aria-checked={on}
              onClick={() => {
                setLocal(o.key)
                autosave({ pace: o.key, kcal_adjustment: o.kcal }, 0)
              }}
              className="choice w-full rounded-card p-5 text-left"
            >
              <div className="flex items-start gap-4">
                <Icon size={19} className={`mt-0.5 shrink-0 ${on ? 'text-sel' : 'text-muted'}`} />
                <span className="flex-1 text-[16px] font-bold">{t(m.title)}</span>
                <span className="text-right">
                  <span className="block text-[15px] font-bold tabular-nums">
                    {sign}
                    {fmtNum(o.kg_per_month)} {t('goals.perMonth')}
                  </span>
                  <span className="block text-[13px] tabular-nums text-muted">
                    {sign}
                    {o.kcal} {t('common.kcal')}
                  </span>
                </span>
              </div>
              <p className="mt-3 pl-10 text-[14px] leading-snug text-muted">{t(m.desc)}</p>
            </button>
          )
        })}
      </div>
    </>
  )
}

/* ---------- basics + units ---------- */
export function BasicsCard({ autosave }: { autosave: (p: Partial<Profile>, d?: number) => void }) {
  const { t, i18n } = useTranslation()
  const { data: p } = useProfile()
  const [open, setOpen] = useState(true)
  const [h, setH] = useState<string | null>(null)
  const yr = new Date().getFullYear()
  const [by, bm, bd] = (p?.birthday_date ?? '').split('-').map(Number)
  const setBirthday = (y: number, m: number, d: number) => {
    const dim = new Date(y, m, 0).getDate()
    autosave({ birthday_date: `${y}-${String(m).padStart(2, '0')}-${String(Math.min(d, dim)).padStart(2, '0')}` }, 0)
  }
  const months = Array.from({ length: 12 }, (_, i) => new Intl.DateTimeFormat(i18n.language === 'uk' ? 'uk-UA' : 'en-US', { month: 'long' }).format(new Date(2000, i, 1)))
  const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
  return (
    <>
      <SectionHead icon={<IdCard size={18} />} title={t('goals.basics')} right={<ToggleChev open={open} onClick={() => setOpen(!open)} />} />
      {open && (
        <Card className="space-y-5 p-5">
          <div className="grid grid-cols-2 gap-4">
            <label>
              <span className="mb-2 block px-1 text-[13px] text-muted">{t('goals.height')}</span>
              <TextInput data-testid="profile-height" inputMode="numeric" value={h ?? (p?.growth_cm != null ? String(p.growth_cm) : '')} suffix={t('common.cm')} onChange={(e) => {
                setH(e.target.value)
                const v = parseFloat(e.target.value)
                if (v >= 80 && v <= 260) autosave({ growth_cm: v })
              }} onBlur={() => setH(null)} />
            </label>
            <label>
              <span className="mb-2 block px-1 text-[13px] text-muted">{t('goals.sex')}</span>
              <Select data-testid="profile-sex" value={p?.sex ?? ''} onChange={(e) => autosave({ sex: e.target.value as 'male' | 'female' }, 0)}>
                <option value="" disabled>
                  —
                </option>
                <option value="male">{t('goals.male')}</option>
                <option value="female">{t('goals.female')}</option>
              </Select>
            </label>
          </div>
          <div>
            <span className="mb-2 block px-1 text-[13px] text-muted">{t('goals.birthday')}</span>
            <div className="grid grid-cols-[1fr_1.4fr_0.9fr] gap-2">
              <Select data-testid="birth-year" aria-label="year" value={by || ''} onChange={(e) => setBirthday(+e.target.value, bm || 1, bd || 1)}>
                <option value="" disabled>
                  —
                </option>
                {Array.from({ length: 95 }, (_, i) => yr - 10 - i).map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </Select>
              <Select data-testid="birth-month" aria-label="month" value={bm || ''} onChange={(e) => setBirthday(by || yr - 25, +e.target.value, bd || 1)}>
                <option value="" disabled>
                  —
                </option>
                {months.map((m, i) => (
                  <option key={i} value={i + 1}>
                    {cap(m)}
                  </option>
                ))}
              </Select>
              <Select data-testid="birth-day" aria-label="day" value={bd || ''} onChange={(e) => setBirthday(by || yr - 25, bm || 1, +e.target.value)}>
                <option value="" disabled>
                  —
                </option>
                {Array.from({ length: 31 }, (_, i) => i + 1).map((d) => (
                  <option key={d}>{d}</option>
                ))}
              </Select>
            </div>
          </div>
        </Card>
      )}
    </>
  )
}

function ToggleChev({ open, onClick }: { open: boolean; onClick: () => void }) {
  return (
    <button aria-expanded={open} aria-label="toggle" onClick={onClick} className="flex h-10 w-10 items-center justify-center rounded-input border border-line bg-card2 text-muted transition-transform active:scale-95">
      <ChevronUp size={16} className={`transition-transform ${open ? '' : 'rotate-180'}`} />
    </button>
  )
}

export function UnitsCard({ autosave }: { autosave: (p: Partial<Profile>, d?: number) => void }) {
  const { t } = useTranslation()
  const { data: p } = useProfile()
  const [open, setOpen] = useState(true)
  const row = (label: string, field: keyof Profile, val: string | null | undefined, opts: [string, string][], def: string) => (
    <label>
      <span className="mb-2 block px-1 text-[13px] text-muted">{label}</span>
      <Select value={val ?? def} onChange={(e) => autosave({ [field]: e.target.value } as Partial<Profile>, 0)}>
        {opts.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </Select>
    </label>
  )
  return (
    <>
      <SectionHead icon={<Ruler size={18} />} title={t('goals.units')} right={<ToggleChev open={open} onClick={() => setOpen(!open)} />} />
      {open && (
        <Card className="p-5">
          <div className="grid grid-cols-2 gap-4">
            {row(t('goals.unitWeight'), 'unit_weight', p?.unit_weight, [['kg', t('common.kg')], ['lb', t('common.lb')]], 'kg')}
            {row(t('goals.unitLength'), 'unit_length', p?.unit_length, [['cm', t('common.cm')], ['in', t('common.in')]], 'cm')}
            {row(t('goals.unitVolume'), 'unit_volume', p?.unit_volume, [['ml', t('common.ml')], ['oz', 'oz']], 'ml')}
            {row(t('goals.unitPortion'), 'unit_portion', p?.unit_portion, [['g', t('common.g')], ['oz', 'oz']], 'g')}
            {row(t('goals.unitEnergy'), 'unit_energy', p?.unit_energy, [['kcal', t('common.kcal')], ['kj', t('common.kj')]], 'kcal')}
          </div>
          <p className="mt-5 px-1 text-[12px] leading-snug text-muted">{t('goals.unitsNote')}</p>
        </Card>
      )}
    </>
  )
}

/* ---------- activity + water ---------- */
const ACTS = [
  { v: 1.2, icon: Sofa, k: 'act1' },
  { v: 1.375, icon: Footprints, k: 'act2' },
  { v: 1.55, icon: Activity, k: 'act3' },
  { v: 1.725, icon: Dumbbell, k: 'act4' },
  { v: 1.9, icon: Flame, k: 'act5' },
] as const

export function ActivityCards({ autosave }: { autosave: (p: Partial<Profile>, d?: number) => void }) {
  const { t } = useTranslation()
  const { data: p } = useProfile()
  const [local, setLocal] = useState<number | null>(null)
  const cur = local ?? p?.activity_coefficient ?? null
  return (
    <>
      <SectionHead icon={<Activity size={18} />} title={t('goals.activity')} sub={t('goals.activitySub')} />
      <div className="space-y-3" role="radiogroup">
        {ACTS.map(({ v, icon: Icon, k }) => {
          const on = cur != null && Math.abs(cur - v) < 0.001
          return (
            <button key={v} data-testid={`activity-${k}`} role="radio" aria-checked={on} onClick={() => {
              setLocal(v)
              autosave({ activity_coefficient: v }, 0)
            }} className="choice flex w-full items-center gap-4 rounded-card px-5 py-4 text-left">
              <Icon size={21} className={`shrink-0 ${on ? 'text-sel' : 'text-muted'}`} />
              <span>
                <span className="block text-[16px] font-bold">{t(`goals.${k}`)}</span>
                <span className="block text-[13px] leading-snug text-muted">{t(`goals.${k}d`)}</span>
              </span>
            </button>
          )
        })}
      </div>
    </>
  )
}

export function WaterGoal({ autosave }: { autosave: (p: Partial<Profile>, d?: number) => void }) {
  const { t } = useTranslation()
  const { data: p } = useProfile()
  const { data: plan } = usePlan()
  const [txt, setTxt] = useState<string | null>(null)
  const goal = p?.water_goal_ml ?? plan?.water_goal_ml ?? 2000
  return (
    <>
      <SectionHead icon={<Droplet size={18} />} title={t('goals.water')} sub={t('goals.waterSub')} />
      <div className="grid grid-cols-4 gap-2.5">
        {[1500, 2000, 2500, 3000].map((ml) => (
          <button key={ml} aria-pressed={goal === ml} onClick={() => {
            setTxt(null)
            autosave({ water_goal_ml: ml }, 0)
          }} className={`choice h-[52px] rounded-input text-[15px] font-bold tabular-nums ${goal === ml ? '' : 'text-muted'}`}>
            {(ml / 1000).toFixed(1).replace('.', ',')} {t('common.l')}
          </button>
        ))}
      </div>
      <Card className="mt-3 p-5">
        <p className="mb-3 px-1 text-[13px] text-muted">{t('goals.waterCustom')}</p>
        <TextInput inputMode="numeric" value={txt ?? String(goal)} suffix={t('common.ml')} aria-label={t('goals.waterCustom')} onChange={(e) => {
          setTxt(e.target.value)
          const v = parseInt(e.target.value)
          if (v >= 500 && v <= 8000) autosave({ water_goal_ml: v })
        }} onBlur={() => setTxt(null)} />
      </Card>
    </>
  )
}

/* ---------- numbers in plain words ---------- */
function NumberCard({ label, mark, children, what, action }: { label: string; mark: string; children: React.ReactNode; what: string; action?: React.ReactNode }) {
  const { t } = useTranslation()
  return (
    <Card className="relative mb-4 overflow-hidden p-6">
      <span aria-hidden className="pointer-events-none font-display absolute right-4 top-2 select-none text-[56px] font-bold leading-none tracking-tight text-fg/[0.06]">
        {mark}
      </span>
      <p className="eyebrow relative mb-3">{label}</p>
      <div className="font-display relative text-[24px] font-medium leading-[1.3]">
        {children}{' '}
        <Explain label={<span className="font-sans text-[13px]">{t('common.what')}</span>} className="whitespace-nowrap">
          {what}
        </Explain>
      </div>
      {action && <div className="relative mt-5">{action}</div>}
    </Card>
  )
}

export function NumbersCards({ onAddMeasures }: { onAddMeasures: () => void }) {
  const { t } = useTranslation()
  const { data: plan } = usePlan()
  const u = useUnits()
  if (!plan) return <Skeleton className="h-40" />
  const bmiColor = plan.bmi_category === 'normal' ? 'text-carb' : plan.bmi_category === 'under' ? 'text-protein' : plan.bmi_category === 'obese' ? 'text-workout' : 'text-fat'
  const bmiKey = plan.bmi_category ? `goals.bmi_${plan.bmi_category}` : ''
  const miss = plan.body_fat_missing.map((m) => t(`goals.miss_${m}`, { defaultValue: m })).join(` ${t('common.or')} `)
  return (
    <>
      <SectionHead icon={<FlaskConical size={18} />} title={t('goals.numbers')} sub={t('goals.numbersSub')} />
      {plan.bmi != null && (
        <NumberCard label={t('goals.bmiLabel')} mark="BMI" what={t('goals.bmiWhat')}>
          {t('goals.bmiText')} <b className="font-bold">{fmtNum(plan.bmi)}</b>. <span className={`font-bold ${bmiColor}`}>{t(bmiKey)}.</span>
        </NumberCard>
      )}
      <NumberCard
        label={t('goals.bfLabel')}
        mark="BF%"
        what={t('goals.bfWhat')}
        action={
          plan.body_fat_pct == null && (
            <button className="flex h-[44px] items-center gap-3 rounded-full border border-line2 bg-card2 px-6 text-[14px] font-bold transition-transform active:scale-95" onClick={onAddMeasures}>
              {t('goals.addMeasures')} ↓
            </button>
          )
        }
      >
        {plan.body_fat_pct != null ? (
          <>
            {t('goals.bfText')} <b className="font-bold">{fmtNum(plan.body_fat_pct)}%</b>.
          </>
        ) : (
          t('goals.bfMissing', { fields: miss || '—' })
        )}
      </NumberCard>
      {plan.bmr != null && (
        <NumberCard label={t('goals.bmrLabel')} mark="BMR" what={t('goals.bmrWhat')}>
          {t('goals.bmrText')} <b className="font-bold">{u.e(plan.bmr)}</b> {u.kj ? t('common.kj') + '.' : t('goals.bmrUnit')}
        </NumberCard>
      )}
      {plan.tdee != null && (
        <NumberCard label={t('goals.tdeeLabel')} mark="TDEE" what={t('goals.tdeeWhat')}>
          {t('goals.tdeeText')} <b className="font-bold">{u.e(plan.tdee)}</b> {u.eLabel}.
        </NumberCard>
      )}
    </>
  )
}

/* ---------- plan card ---------- */
export function PlanCard({ autosave, compact }: { autosave: (p: Partial<Profile>, d?: number) => void; compact?: boolean }) {
  const { t, i18n } = useTranslation()
  const { data: plan } = usePlan()
  const u = useUnits()
  const [edit, setEdit] = useState(false)
  const [val, setVal] = useState('')
  const [how, setHow] = useState(false)
  if (!plan) return <Skeleton className="h-64" />
  const kcal = plan.kcal_per_day
  const macros = [
    { k: 'protein', l: t('goals.protein'), v: plan.protein_g, c: 'text-protein' },
    { k: 'fat', l: t('goals.fat'), v: plan.fat_g, c: 'text-fat' },
    { k: 'carbs', l: t('goals.carbs'), v: plan.carb_g, c: 'text-carb' },
  ]
  const line = plan.goal === 'maintain' || plan.target_kg == null ? t('goals.maintainLine') : t('goals.toReach', { kg: fmtNum(u.w(plan.target_kg)).replace(',0', '') })
  return (
    <section>
      <p className="eyebrow mb-5 flex items-center gap-2.5 px-1">
        <Sparkles size={16} className="text-sel" /> {t('goals.plan')}
      </p>
      <p className="font-display px-1 text-[22px] leading-snug text-muted">{line}</p>
      <div className="mt-2 flex items-end gap-3 px-1">
        {edit ? (
          <input autoFocus inputMode="numeric" aria-label={t('goals.customKcal')} value={val} onChange={(e) => setVal(e.target.value)} className="font-display w-[167px] bg-transparent text-[60px] font-semibold leading-none outline-none" />
        ) : (
          <span data-testid="plan-kcal" className="font-display text-[72px] font-semibold leading-[1]">{kcal != null ? u.e(kcal) : '—'}</span>
        )}
        <span className="mb-3 flex items-center gap-2 text-[15px] font-semibold text-muted">
          <button aria-label={t('goals.customKcal')} className="transition-colors active:text-sel" onClick={() => { setVal(String(kcal ?? '')); setEdit(true) }}>
            <Pencil size={17} />
          </button>
          {u.eLabel}/{i18n.language === 'uk' ? 'добу' : 'day'}
        </span>
        {edit && (
          <button aria-label={t('common.save')} className="btn-fab mb-3 ml-auto !h-12 !w-12 !rounded-input" onClick={() => {
            const n = parseInt(val)
            if (n >= 800 && n <= 10000) autosave({ custom_kcal_per_day: u.kj ? Math.round(n / 4.184) : n }, 0)
            setEdit(false)
          }}>
            <Check size={18} />
          </button>
        )}
      </div>
      {plan.kcal_is_custom && !edit && (
        <button className="mt-2 px-1 text-[13px] text-accent" onClick={() => autosave({ custom_kcal_per_day: null }, 0)}>
          {t('goals.resetKcal')}
        </button>
      )}
      <div className="mt-6 grid grid-cols-3 gap-3">
        {macros.map((m) => (
          <div key={m.l} className="flex flex-col items-center rounded-card border border-line bg-card py-5">
            <span className={`text-[11px] font-bold uppercase tracking-[0.08em] ${m.c}`}>{m.l}</span>
            <span data-testid={`plan-${m.k}`} className={`font-display mt-2 text-[36px] font-semibold leading-none ${m.c}`}>
              {m.v ?? '—'}
              <span className="ml-1 font-sans text-[14px] font-semibold">{t('common.g')}</span>
            </span>
          </div>
        ))}
      </div>
      <div className="mt-5 px-1 text-right">
        <button className="text-[13px] text-muted" aria-expanded={how} onClick={() => setHow(!how)}>
          {t('goals.how')}
        </button>
        {how && <p className="anim-fade mt-3 rounded-input border border-line bg-card p-4 text-left text-[12px] leading-relaxed text-muted">{t('goals.howText')}</p>}
      </div>
      {plan.weeks_to_goal != null && plan.goal_date && plan.goal !== 'maintain' && (
        <div className="mt-6 px-1">
          <p className="font-display text-[22px] leading-snug text-muted">{t('goals.eta', { n: plan.weeks_to_goal, date: fmtDate(plan.goal_date, i18n.language) })}</p>
          <Explain label={<span className="text-[13px]">{t('goals.etaWhat')}</span>} className="mt-2 inline-block">
            {t('goals.etaExplain')}
          </Explain>
        </div>
      )}
      {!compact && (
        <div className="mt-6 border-t border-line pt-6">
          <div className="mb-3 flex justify-between px-1 text-[13px] tabular-nums text-muted">
            <span>{t('goals.completeness')}</span>
            <span>{plan.profile_completeness_pct}%</span>
          </div>
          <ProgressBar pct={plan.profile_completeness_pct} height={8} />
        </div>
      )}
    </section>
  )
}

export function DirectionSection({ autosave }: { autosave: (p: Partial<Profile>, d?: number) => void }) {
  const { t } = useTranslation()
  const { data: p } = useProfile()
  return (
    <>
      <SectionHead icon={<Target size={18} />} title={t('goals.direction')} sub={t('goals.directionSub')} />
      <GoalTiles autosave={autosave} />
      <div className="mt-3">
        <WeightSteppers autosave={autosave} />
      </div>
      {(p?.goal === 'lose' || p?.goal === 'gain') && <PaceCards autosave={autosave} />}
    </>
  )
}

export function useGoToMeasurements() {
  const navigate = useNavigate()
  return () => navigate('/?open=measurements')
}
