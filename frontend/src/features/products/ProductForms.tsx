import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Cookie, Moon, Sun, Utensils } from 'lucide-react'
import { useAddEntry, useCreateProduct, useUpdateProduct } from '../../api/hooks'
import type { BarcodeHint, Nutrients, Product } from '../../api/types'
import { Field, Modal, Sheet, Spinner, TextInput, Toggle } from '../../components/ui'
import { guessMeal } from '../../lib/date'
import { useFeedback } from '../../lib/feedback'

export const MEAL_ICONS = { 1: Sun, 2: Utensils, 3: Moon, 4: Cookie } as const
export const MEAL_KEYS = { 1: 'diary.breakfast', 2: 'diary.lunch', 3: 'diary.dinner', 4: 'diary.snack' } as const

export function scale(p: Nutrients, grams: number): Nutrients {
  const f = grams / 100
  const o = {} as Nutrients
  for (const k of Object.keys(p) as (keyof Nutrients)[]) o[k] = Math.round((p[k] ?? 0) * f * 10) / 10
  return o
}

/* ---------- add product to diary ---------- */
export function ProductSheet({ product, date, meal, onClose, onAdded }: { product: Product | null; date: string; meal?: number; onClose: () => void; onAdded?: () => void }) {
  const { t } = useTranslation()
  const add = useAddEntry()
  const fb = useFeedback()
  const [grams, setGrams] = useState<string | null>(null)
  const [m, setM] = useState<number>(meal ?? guessMeal())
  if (!product) return null
  const g = parseFloat((grams ?? String(product.default_portion_g ?? 100)).replace(',', '.')) || 0
  const n = scale(product.per100, g)
  return (
    <Sheet open onClose={onClose} title={product.title} testId="product-sheet">
      {product.brand && <p className="-mt-2 mb-3 text-muted">{product.brand}</p>}
      {product.estimated && (
        <p className="mb-3 rounded-input border border-line bg-field px-3 py-2 text-sm text-accent">
          {t('scan.estimatedNote')}
          {product.source_url && /^https?:\/\//.test(product.source_url) && (
            <>
              {' · '}
              <a href={product.source_url} target="_blank" rel="noopener noreferrer" className="underline">
                {t('scan.estimatedSource')}
              </a>
            </>
          )}
        </p>
      )}
      <div className="mb-4 grid grid-cols-4 gap-2 text-center text-sm">
        {[
          [t('common.kcal'), n.calories, 'text-fg'],
          ['Б', n.proteins, 'text-protein'],
          ['Ж', n.fats, 'text-fat'],
          ['В', n.carbohydrates, 'text-carb'],
        ].map(([l, v, c], i) => (
          <div key={l as string} className="rounded-input border border-line bg-field py-3">
            <div data-testid={`sheet-tile-${i}`} className={`font-display text-[26px] font-semibold leading-none ${c}`}>{Math.round(v as number)}</div>
            <div className="mt-1.5 text-[12px] text-muted">{l}</div>
          </div>
        ))}
      </div>
      <p className="mb-4 text-sm text-muted">
        {t('diary.per100')}: {Math.round(product.per100.calories)} {t('common.kcal')} · Б {product.per100.proteins} · Ж {product.per100.fats} · В {product.per100.carbohydrates}
      </p>
      <Field label={t('product.grams')} className="mb-4">
        <TextInput data-testid="sheet-grams" inputMode="decimal" value={grams ?? String(product.default_portion_g ?? 100)} onChange={(e) => setGrams(e.target.value)} suffix={product.is_drink ? t('common.ml') : t('common.g')} autoFocus />
      </Field>
      <div className="mb-5 grid grid-cols-4 gap-2" role="radiogroup" aria-label={t('product.meal')}>
        {([1, 2, 3, 4] as const).map((k) => {
          const Icon = MEAL_ICONS[k]
          return (
            <button key={k} data-testid={`sheet-meal-${k}`} role="radio" aria-checked={m === k} onClick={() => setM(k)} className={`flex flex-col items-center gap-1.5 rounded-input border py-3 text-xs font-semibold transition-colors ${m === k ? 'border-sel bg-card2 text-fg' : 'border-line bg-field text-muted'}`}>
              <Icon size={16} className={m === k ? 'text-sel' : ''} />
              {t(MEAL_KEYS[k])}
            </button>
          )
        })}
      </div>
      <button
        data-testid="sheet-add"
        className="btn-primary flex w-full items-center justify-center gap-2"
        disabled={g <= 0 || add.isPending}
        onClick={() =>
          add.mutate(
            { date, meal: m, grams: g, product_id: product.id },
            {
              onSuccess: () => {
                fb.ok(t('diary.added'))
                onAdded?.()
                onClose()
              },
              onError: fb.error,
            },
          )
        }
      >
        {add.isPending && <Spinner />}
        {t('product.add')}
      </button>
    </Sheet>
  )
}

/* ---------- create / edit product ---------- */
type FormState = Record<string, string>
const NUM_FIELDS: { k: keyof Nutrients; label: string; main?: boolean }[] = [
  { k: 'calories', label: 'product.kcal', main: true },
  { k: 'proteins', label: 'product.proteins', main: true },
  { k: 'fats', label: 'product.fats', main: true },
  { k: 'carbohydrates', label: 'product.carbs', main: true },
  { k: 'fiber', label: 'product.fiber' },
  { k: 'sugar', label: 'product.sugar' },
  { k: 'added_sugar', label: 'product.addedSugar' },
  { k: 'sodium', label: 'product.sodium' },
  { k: 'saturated_fat', label: 'product.satFat' },
]

export function ProductFormModal({ open, onClose, initial, barcode, prefill, onSaved }: { open: boolean; onClose: () => void; initial?: Product | null; barcode?: string; prefill?: BarcodeHint | null; onSaved?: (p: Product) => void }) {
  const { t } = useTranslation()
  const create = useCreateProduct()
  const update = useUpdateProduct()
  const fb = useFeedback()
  const [f, setF] = useState<FormState>(() => ({
    title: initial?.title ?? prefill?.title ?? '',
    brand: initial?.brand ?? prefill?.brand ?? '',
    barcode: initial?.barcode ?? barcode ?? '',
    default_portion_g: initial?.default_portion_g ? String(initial.default_portion_g) : '',
    ...Object.fromEntries(NUM_FIELDS.map((x) => [x.k, initial ? String(initial.per100[x.k] ?? 0) : ''])),
  }))
  const [drink, setDrink] = useState(initial?.is_drink ?? prefill?.is_drink ?? false)
  const [more, setMore] = useState(false)
  const set = (k: string, v: string) => setF((s) => ({ ...s, [k]: v }))
  const num = (v: string) => parseFloat((v || '0').replace(',', '.')) || 0
  const busy = create.isPending || update.isPending

  const submit = () => {
    if (!f.title.trim()) return fb.err(t('product.title_required'))
    const per100 = Object.fromEntries(NUM_FIELDS.map((x) => [x.k, num(f[x.k])])) as unknown as Nutrients
    const body = {
      title: f.title.trim(),
      brand: f.brand.trim() || null,
      barcode: f.barcode.trim() || null,
      is_drink: drink,
      default_portion_g: f.default_portion_g ? num(f.default_portion_g) : null,
      per100,
    }
    const done = (p: Product) => {
      fb.ok(t('product.created'))
      onSaved?.(p)
      onClose()
    }
    if (initial) update.mutate({ id: initial.id, ...body }, { onSuccess: done, onError: fb.error })
    else create.mutate(body, { onSuccess: done, onError: fb.error })
  }

  return (
    <Modal open={open} onClose={onClose} title={initial ? t('product.edit') : t('product.create')} testId="product-form">
      <div className="space-y-4">
        <Field label={t('product.title')}>
          <TextInput data-testid="pf-title" value={f.title} onChange={(e) => set('title', e.target.value)} autoFocus />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t('product.brand')}>
            <TextInput data-testid="pf-brand" value={f.brand} onChange={(e) => set('brand', e.target.value)} />
          </Field>
          <Field label={t('product.barcode')}>
            <TextInput data-testid="pf-barcode" inputMode="numeric" value={f.barcode} onChange={(e) => set('barcode', e.target.value)} />
          </Field>
        </div>
        <p className="eyebrow px-1">{t('product.perHundred')}</p>
        <div className="grid grid-cols-2 gap-3">
          {NUM_FIELDS.filter((x) => x.main || more).map((x) => (
            <Field key={x.k} label={t(x.label)}>
              <TextInput data-testid={`pf-${x.k}`} inputMode="decimal" placeholder="0" value={f[x.k]} onChange={(e) => set(x.k, e.target.value)} />
            </Field>
          ))}
        </div>
        <button type="button" data-testid="pf-more" className="px-1 text-sm font-semibold text-accent" onClick={() => setMore((m) => !m)}>
          {t('product.more')} {more ? '−' : '+'}
        </button>
        <Field label={t('product.defaultPortion')}>
          <TextInput data-testid="pf-portion" inputMode="decimal" value={f.default_portion_g} onChange={(e) => set('default_portion_g', e.target.value)} />
        </Field>
        <div className="flex items-center justify-between px-1">
          <span className="font-semibold">{t('product.isDrink')}</span>
          <Toggle checked={drink} onChange={setDrink} label={t('product.isDrink')} />
        </div>
        <button data-testid="pf-save" className="btn-primary flex w-full items-center justify-center gap-2" disabled={busy} onClick={submit}>
          {busy && <Spinner />}
          {t('common.save')}
        </button>
      </div>
    </Modal>
  )
}
