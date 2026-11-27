import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { ChevronDown, ChevronUp, Search, X } from 'lucide-react'
import { useDeleteEntry, usePatchEntry, useProductSearch } from '../../api/hooks'
import type { Entry, Product } from '../../api/types'
import { Spinner } from '../../components/ui'
import { useFeedback } from '../../lib/feedback'
import { fmtNum, useUnits } from '../../lib/units'
import { MEAL_ICONS, MEAL_KEYS, ProductFormModal, ProductSheet } from '../products/ProductForms'

/** Generic expandable card used by meals, water, measurements, workouts. */
export function Collapsible({ icon, title, sub, right, open, onToggle, children, id, accent, className = '' }: { icon: ReactNode; title: string; sub?: string; right?: ReactNode; open: boolean; onToggle: () => void; children?: ReactNode; id?: string; accent?: 'amber' | 'red'; className?: string }) {
  const tint = accent === 'red' ? 'bg-[#e11d48]/10' : 'bg-accent/10'
  const ref = useRef<HTMLDivElement>(null)
  return (
    <div ref={ref} id={id} className={`mb-3.5 overflow-hidden rounded-[28px] border border-line bg-card ${className}`}>
      <button aria-expanded={open} onClick={onToggle} className={`flex w-full items-center gap-4 px-[18px] py-[18px] text-left transition-colors ${open ? tint : ''}`}>
        <span className={`flex h-[56px] w-[56px] shrink-0 items-center justify-center rounded-full ${open ? 'bg-card2' : 'bg-field'} text-muted`}>{icon}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[22px] font-extrabold leading-tight">{title}</span>
          {sub && <span className="block truncate text-[18px] text-muted">{sub}</span>}
        </span>
        {right}
        <span className={`flex h-[46px] w-[46px] shrink-0 items-center justify-center rounded-full ${open ? 'bg-accent/25 text-accent' : 'bg-field text-muted'}`}>{open ? <ChevronUp size={22} /> : <ChevronDown size={22} />}</span>
      </button>
      {open && <div className="anim-fade">{children}</div>}
    </div>
  )
}

function EntryRow({ e }: { e: Entry }) {
  const { t } = useTranslation()
  const patch = usePatchEntry()
  const del = useDeleteEntry()
  const fb = useFeedback()
  const u = useUnits()
  const [edit, setEdit] = useState(false)
  const [val, setVal] = useState(String(e.grams))
  const commit = () => {
    setEdit(false)
    const g = parseFloat(val.replace(',', '.'))
    if (g > 0 && g !== e.grams) patch.mutate({ id: e.id, grams: g }, { onError: fb.error })
  }
  return (
    <div className="flex items-center gap-2 py-3.5">
      <div className="min-w-0 flex-1">
        <p className="truncate text-[21px] font-medium leading-tight">
          {e.approximate && <span className="mr-1 text-muted">≈</span>}
          {e.product}
        </p>
        <p className="mt-1 text-[18px] tracking-wide">
          <span className="text-protein">{Math.round(e.proteins)}б</span> <span className="text-muted">·</span> <span className="text-fat">{Math.round(e.fats)}ж</span> <span className="text-muted">·</span> <span className="text-carb">{Math.round(e.carbohydrates)}в</span>
        </p>
      </div>
      {edit ? (
        <input autoFocus inputMode="decimal" aria-label={t('diary.entryEdit')} value={val} onChange={(x) => setVal(x.target.value)} onBlur={commit} onKeyDown={(x) => x.key === 'Enter' && commit()} className="w-[76px] rounded-xl bg-field px-2 py-1.5 text-right text-[21px] outline-none" />
      ) : (
        <button className="w-[84px] shrink-0 text-right text-[22px] tabular-nums" aria-label={`${t('diary.entryEdit')}: ${e.grams}`} onClick={() => { setVal(String(e.grams)); setEdit(true) }}>
          {fmtNum(e.grams, 0)} <span className="text-[16px] text-muted">{e.is_drink ? t('common.ml') : t('common.g')}</span>
        </button>
      )}
      <span className="w-[58px] shrink-0 text-right text-[22px] font-medium tabular-nums">{u.e(e.calories)}</span>
      <button aria-label={t('common.delete')} disabled={del.isPending} className="flex h-9 w-9 shrink-0 items-center justify-center text-muted" onClick={() => del.mutate(e.id, { onSuccess: () => fb.ok(t('diary.entryDeleted')), onError: fb.error })}>
        <X size={20} />
      </button>
    </div>
  )
}

function InlineSearch({ date, meal }: { date: string; meal: number }) {
  const { t } = useTranslation()
  const [q, setQ] = useState('')
  const [dq, setDq] = useState('')
  const [pick, setPick] = useState<Product | null>(null)
  const [creating, setCreating] = useState(false)
  useEffect(() => {
    const id = setTimeout(() => setDq(q.trim()), 300)
    return () => clearTimeout(id)
  }, [q])
  const res = useProductSearch(dq)
  return (
    <div className="px-[18px] pb-5 pt-4">
      <div className="flex gap-3">
        <label className="flex h-[68px] min-w-0 flex-1 items-center gap-3 rounded-[22px] bg-field px-5">
          <Search size={26} className="shrink-0 text-muted" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('diary.findProduct')} aria-label={t('diary.findProduct')} className="min-w-0 flex-1 bg-transparent text-[21px] outline-none" />
          {res.isFetching && <Spinner size={16} />}
        </label>
        <button className="h-[68px] shrink-0 rounded-[22px] bg-field px-6 text-[20px] font-semibold" onClick={() => setCreating(true)}>
          {t('diary.create')}
        </button>
      </div>
      {dq && (
        <ul className="mt-3 max-h-[340px] divide-y divide-line overflow-y-auto rounded-[22px] bg-field" aria-label={t('common.search')}>
          {res.data?.length === 0 && !res.isFetching && <li className="p-4 text-muted">{t('diary.noResults')}</li>}
          {res.data?.map((p) => (
            <li key={p.id}>
              <button className="flex w-full items-center gap-3 px-4 py-3 text-left" onClick={() => setPick(p)}>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[18px] font-semibold">
                    {p.title}
                    {p.is_mine && <span className="ml-2 rounded-full bg-accent/20 px-2 py-0.5 text-[11px] font-bold text-accent">{t('diary.mine')}</span>}
                  </span>
                  <span className="block truncate text-[14px] text-muted">
                    {p.brand ? p.brand + ' · ' : ''}
                    {t('diary.per100')}: {Math.round(p.per100.calories)} {t('common.kcal')} · Б {fmtNum(p.per100.proteins)} · Ж {fmtNum(p.per100.fats)} · В {fmtNum(p.per100.carbohydrates)}
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {pick && <ProductSheet product={pick} date={date} meal={meal} onClose={() => setPick(null)} onAdded={() => setQ('')} />}
      {creating && <ProductFormModal open onClose={() => setCreating(false)} onSaved={(p) => setPick(p)} />}
    </div>
  )
}

export function MealCard({ meal, entries, date, open, onToggle }: { meal: 1 | 2 | 3 | 4; entries: Entry[]; date: string; open: boolean; onToggle: () => void }) {
  const { t } = useTranslation()
  const u = useUnits()
  const Icon = MEAL_ICONS[meal]
  const kcal = entries.reduce((s, e) => s + e.calories, 0)
  const names = entries.map((e) => e.product).join(', ')
  return (
    <Collapsible
      id={`meal-${meal}`}
      open={open}
      onToggle={onToggle}
      icon={<Icon size={26} />}
      title={t(MEAL_KEYS[meal])}
      sub={names || t('common.empty')}
      right={kcal > 0 ? <span className="shrink-0 rounded-full border border-accent/60 px-3.5 py-1.5 text-[19px] font-bold text-sel">{u.e(kcal)} {u.eLabel}</span> : <span className="shrink-0 pr-1 text-[20px] font-semibold text-fg/90">0 {u.eLabel}</span>}
    >
      <div className="px-[18px]">
        {entries.length > 0 && (
          <>
            <div className="flex items-center gap-2 pb-2 pt-5 text-[15px] font-bold tracking-wide text-muted">
              <span className="flex-1">{t('diary.colName')}</span>
              <span className="w-[84px] text-right">{t('diary.colPortion')}</span>
              <span className="w-[58px] text-right">{u.kj ? t('common.kj').toUpperCase() : t('diary.colKcal')}</span>
              <span className="w-9" />
            </div>
            <div className="divide-y divide-line">
              {entries.map((e) => (
                <EntryRow key={e.id} e={e} />
              ))}
            </div>
          </>
        )}
      </div>
      <InlineSearch date={date} meal={meal} />
    </Collapsible>
  )
}
