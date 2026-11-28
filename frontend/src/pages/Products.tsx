import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Box, Pencil, Plus, Search, Trash2 } from 'lucide-react'
import { useDeleteProduct, useMyProducts, useProductSearch } from '../api/hooks'
import type { Product } from '../api/types'
import { Card, PageTitle, Skeleton, Spinner } from '../components/ui'
import { ProductFormModal, ProductSheet } from '../features/products/ProductForms'
import { useFeedback } from '../lib/feedback'
import { fmtNum } from '../lib/units'
import { todayISO } from '../lib/date'

function Row({ p, onPick, onEdit, onDelete }: { p: Product; onPick: () => void; onEdit?: () => void; onDelete?: () => void }) {
  const { t } = useTranslation()
  return (
    <li data-testid="product-row" className="flex items-center gap-2 py-3">
      <button className="min-w-0 flex-1 text-left" onClick={onPick}>
        <span data-testid="product-row-title" className="block truncate text-[14px] font-semibold">{p.title}</span>
        <span className="mt-0.5 block truncate text-[11.5px] text-muted">
          {p.brand ? p.brand + ' · ' : ''}
          {Math.round(p.per100.calories)} {t('common.kcal')} · Б {fmtNum(p.per100.proteins)} · Ж {fmtNum(p.per100.fats)} · В {fmtNum(p.per100.carbohydrates)} {t('diary.per100')}
        </span>
      </button>
      {onEdit && (
        <button data-testid="product-edit" aria-label={t('common.edit')} className="p-2 text-muted transition-colors active:text-sel" onClick={onEdit}>
          <Pencil size={14} />
        </button>
      )}
      {onDelete && (
        <button data-testid="product-delete" aria-label={t('common.delete')} className="p-2 text-muted transition-colors active:text-workout" onClick={onDelete}>
          <Trash2 size={14} />
        </button>
      )}
    </li>
  )
}

export default function ProductsPage() {
  const { t } = useTranslation()
  const mine = useMyProducts()
  const del = useDeleteProduct()
  const fb = useFeedback()
  const [q, setQ] = useState('')
  const [dq, setDq] = useState('')
  const [form, setForm] = useState<{ p: Product | null } | null>(null)
  const [pick, setPick] = useState<Product | null>(null)
  useEffect(() => {
    const id = setTimeout(() => setDq(q.trim()), 300)
    return () => clearTimeout(id)
  }, [q])
  const search = useProductSearch(dq)
  const remove = async (p: Product) => {
    if (await fb.confirm(t('products.deleteConfirm'), { danger: true, okLabel: t('common.delete') })) del.mutate(p.id, { onSuccess: () => fb.ok(t('common.deleted')), onError: fb.error })
  }
  return (
    <div>
      <div className="flex items-center justify-between">
        <PageTitle>{t('products.title')}</PageTitle>
        <button data-testid="products-add" aria-label={t('product.create')} className="btn-fab mb-6 !h-11 !w-11 !rounded-input" onClick={() => setForm({ p: null })}>
          <Plus size={19} />
        </button>
      </div>
      <label className="field-focus mb-5 flex h-[46px] items-center gap-3 rounded-input border border-line bg-card px-4">
        <Search size={17} className="text-muted" />
        <input data-testid="products-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('products.search')} aria-label={t('products.search')} className="min-w-0 flex-1 bg-transparent text-[13.5px] outline-none" />
        {search.isFetching && <Spinner size={13} />}
      </label>
      {dq ? (
        <Card className="px-5 py-2">
          <ul className="divide-y divide-line">
            {search.data?.length === 0 && !search.isFetching && <li className="py-4 text-[14px] text-muted">{t('diary.noResults')}</li>}
            {search.data?.map((p) => <Row key={p.id} p={p} onPick={() => setPick(p)} onEdit={p.is_mine ? () => setForm({ p }) : undefined} />)}
          </ul>
        </Card>
      ) : (
        <>
          <h2 className="eyebrow mb-3 px-1">{t('products.mine')}</h2>
          {mine.isLoading && <Skeleton className="h-32" />}
          {mine.data?.length === 0 && (
            <div data-testid="products-empty" className="rounded-card border border-dashed border-line2 px-6 py-10 text-center">
              <Box size={26} className="mx-auto mb-3 text-sel" strokeWidth={1.5} />
              <p className="text-[14px] leading-snug text-muted">{t('products.emptyMine')}</p>
            </div>
          )}
          {!!mine.data?.length && (
            <Card className="px-5 py-2">
              <ul className="divide-y divide-line">
                {mine.data.map((p) => (
                  <Row key={p.id} p={p} onPick={() => setPick(p)} onEdit={() => setForm({ p })} onDelete={() => remove(p)} />
                ))}
              </ul>
            </Card>
          )}
        </>
      )}
      {form && <ProductFormModal key={form.p?.id ?? 'new'} open initial={form.p} onClose={() => setForm(null)} />}
      {pick && <ProductSheet product={pick} date={todayISO()} onClose={() => setPick(null)} />}
    </div>
  )
}
