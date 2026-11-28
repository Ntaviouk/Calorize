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
export function Collapsible({ icon, title, sub, right, open, onToggle, children, id, accent, className = '' }: { icon: ReactNode; title: string; sub?: string; right?: ReactNode; open: boolean; onToggle: () => void; children?: ReactNode; id?: string; accent?: 'red'; className?: string }) {
  const tint = accent === 'red' ? 'bg-workout/10' : 'bg-card2/60'
  const ref = useRef<HTMLDivElement>(null)
  return (
    <div ref={ref} id={id} className={`mb-3 overflow-hidden rounded-card border border-line bg-card ${className}`}>
      <button data-testid={id ? `${id}-toggle` : undefined} aria-expanded={open} onClick={onToggle} className={`flex w-full items-center gap-4 px-[18px] py-4 text-left transition-colors ${open ? tint : ''}`}>
        <span className={`flex h-[42px] w-[42px] shrink-0 items-center justify-center rounded-full border border-line ${open ? 'bg-card2 text-sel' : 'bg-field text-muted'}`}>{icon}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[16px] font-bold leading-tight">{title}</span>
          {sub && <span className="block truncate text-[13px] text-muted">{sub}</span>}
        </span>
        {right}
        <span className={`flex h-[32px] w-[32px] shrink-0 items-center justify-center rounded-full ${open ? 'bg-card2 text-sel' : 'text-muted'}`}>{open ? <ChevronUp size={17} /> : <ChevronDown size={17} />}</span>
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
    <div data-testid="entry-row" className="flex items-center gap-2 py-3.5">
      <div className="min-w-0 flex-1">
        <p data-testid="entry-product" className="truncate text-[16px] font-medium leading-tight">
          {e.approximate && <span className="mr-1 text-muted">≈</span>}
          {e.product}
        </p>
        <p className="mt-1 text-[13px] tabular-nums">
          <span className="text-protein">{Math.round(e.proteins)}б</span> <span className="text-muted">·</span> <span className="text-fat">{Math.round(e.fats)}ж</span> <span className="text-muted">·</span> <span className="text-carb">{Math.round(e.carbohydrates)}в</span>
        </p>
      </div>
      {edit ? (
        <input data-testid="entry-grams-input" autoFocus inputMode="decimal" aria-label={t('diary.entryEdit')} value={val} onChange={(x) => setVal(x.target.value)} onBlur={commit} onKeyDown={(x) => x.key === 'Enter' && commit()} className="field-focus-self w-[58px] rounded-xl border border-line bg-field px-2 py-1.5 text-right text-[16px] outline-none" />
      ) : (
        <button data-testid="entry-grams" className="w-[64px] shrink-0 text-right text-[16px] tabular-nums transition-colors active:text-sel" aria-label={`${t('diary.entryEdit')}: ${e.grams}`} onClick={() => { setVal(String(e.grams)); setEdit(true) }}>
          {fmtNum(e.grams, 0)} <span className="text-[12px] text-muted">{e.is_drink ? t('common.ml') : t('common.g')}</span>
        </button>
      )}
      <span data-testid="entry-kcal" className="w-[44px] shrink-0 text-right text-[16px] font-medium tabular-nums">{u.e(e.calories)}</span>
      <button data-testid="entry-delete" aria-label={t('common.delete')} disabled={del.isPending} className="flex h-9 w-9 shrink-0 items-center justify-center text-muted transition-colors active:text-workout disabled:opacity-40" onClick={() => del.mutate(e.id, { onSuccess: () => fb.ok(t('diary.entryDeleted')), onError: fb.error })}>
        <X size={16} />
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
        <label className="field-focus flex h-[48px] min-w-0 flex-1 items-center gap-3 rounded-input border border-line bg-field px-4">
          <Search size={19} className="shrink-0 text-muted" />
          <input data-testid="meal-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('diary.findProduct')} aria-label={t('diary.findProduct')} className="min-w-0 flex-1 bg-transparent text-[16px] outline-none" />
          {res.isFetching && <Spinner size={13} />}
        </label>
        <button data-testid="meal-create-product" className="h-[48px] shrink-0 rounded-input border border-line bg-field px-5 text-[14px] font-semibold transition-transform active:scale-95" onClick={() => setCreating(true)}>
          {t('diary.create')}
        </button>
      </div>
      {dq && (
        <ul data-testid="search-results" className="mt-3 max-h-[258px] divide-y divide-line overflow-y-auto rounded-input border border-line bg-field" aria-label={t('common.search')}>
          {res.data?.length === 0 && !res.isFetching && <li className="p-4 text-[14px] text-muted">{t('diary.noResults')}</li>}
          {res.data?.map((p) => (
            <li key={p.id}>
              <button data-testid="search-result" className="flex w-full items-center gap-3 px-4 py-3 text-left transition-colors active:bg-card2" onClick={() => setPick(p)}>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[13.5px] font-semibold">
                    {p.title}
                    {p.is_mine && <span className="ml-2 rounded-full border border-accent/40 px-2 py-0.5 text-[9px] font-bold uppercase tracking-[0.06em] text-accent">{t('diary.mine')}</span>}
                  </span>
                  <span className="block truncate text-[11px] text-muted">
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
      icon={<Icon size={21} />}
      title={t(MEAL_KEYS[meal])}
      sub={names || t('common.empty')}
      right={kcal > 0 ? <span data-testid={`meal-${meal}-kcal`} className="shrink-0 rounded-full border border-sel/40 px-3.5 py-1.5 text-[14px] font-bold tabular-nums text-sel">{u.e(kcal)} {u.eLabel}</span> : <span data-testid={`meal-${meal}-kcal`} className="shrink-0 pr-1 text-[14px] font-semibold tabular-nums text-muted">0 {u.eLabel}</span>}
    >
      <div className="px-[18px]">
        {entries.length > 0 && (
          <>
            <div className="eyebrow flex items-center gap-2 pb-2 pt-4">
              <span className="flex-1">{t('diary.colName')}</span>
              <span className="w-[64px] text-right">{t('diary.colPortion')}</span>
              <span className="w-[44px] text-right">{u.kj ? t('common.kj').toUpperCase() : t('diary.colKcal')}</span>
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
