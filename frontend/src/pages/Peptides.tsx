import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { FlaskConical, Trash2 } from 'lucide-react'
import { useAddPeptide, useDeletePeptide, usePeptides } from '../api/hooks'
import { Card, Field, PageTitle, Skeleton, Spinner, TextInput } from '../components/ui'
import { useFeedback } from '../lib/feedback'

function nowLocal() {
  const d = new Date()
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
  return d.toISOString().slice(0, 16)
}

export default function PeptidesPage() {
  const { t, i18n } = useTranslation()
  const list = usePeptides()
  const add = useAddPeptide()
  const del = useDeletePeptide()
  const fb = useFeedback()
  const [drug, setDrug] = useState('')
  const [dose, setDose] = useState('')
  const [when, setWhen] = useState(nowLocal)
  const [notes, setNotes] = useState('')
  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!drug.trim()) return
    add.mutate(
      { drug: drug.trim(), dose_mg: dose ? parseFloat(dose.replace(',', '.')) : null, logged_at: new Date(when).toISOString(), notes: notes.trim() || undefined },
      {
        onSuccess: () => {
          setDose('')
          setNotes('')
          setWhen(nowLocal())
          fb.ok(t('common.saved'))
        },
        onError: fb.error,
      },
    )
  }
  const fmt = (iso: string) => new Intl.DateTimeFormat(i18n.language === 'uk' ? 'uk-UA' : 'en-US', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + 'Z'))
  return (
    <div>
      <PageTitle>{t('peptides.title')}</PageTitle>
      <p className="-mt-3 mb-5 px-1 text-muted">{t('peptides.sub')}</p>
      <Card className="mb-5 p-5">
        <form onSubmit={submit} className="space-y-4">
          <Field label={t('peptides.drug')}>
            <TextInput value={drug} onChange={(e) => setDrug(e.target.value)} required placeholder="Ozempic, Mounjaro…" />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t('peptides.dose')}>
              <TextInput inputMode="decimal" value={dose} onChange={(e) => setDose(e.target.value)} suffix={t('common.mg')} />
            </Field>
            <Field label={t('peptides.when')}>
              <TextInput type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} className="[&_input]:text-[11.5px]" />
            </Field>
          </div>
          <Field label={t('peptides.notes')}>
            <TextInput value={notes} onChange={(e) => setNotes(e.target.value)} />
          </Field>
          <button className="btn-primary flex w-full items-center justify-center gap-2" disabled={add.isPending}>
            {add.isPending && <Spinner />}
            {t('peptides.add')}
          </button>
        </form>
      </Card>
      {list.isLoading && <Skeleton className="h-24" />}
      {list.data?.length === 0 && <p className="px-1 text-muted">{t('peptides.empty')}</p>}
      <ul className="space-y-3">
        {list.data?.map((p) => (
          <li key={p.id} className="flex items-center gap-4 rounded-[24px] bg-card p-4">
            <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-accent/20 text-sel">
              <FlaskConical size={18} />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[14.5px] font-bold">
                {p.drug}
                {p.dose_mg != null && <span className="ml-2 text-accent">{p.dose_mg} {t('common.mg')}</span>}
              </span>
              <span className="block text-[10.5px] text-muted">{fmt(p.logged_at)}</span>
              {p.notes && <span className="block truncate text-[10.5px] text-muted">{p.notes}</span>}
            </span>
            <button
              aria-label={t('common.delete')}
              className="p-2 text-muted"
              onClick={async () => {
                if (await fb.confirm(t('peptides.deleteConfirm'), { danger: true, okLabel: t('common.delete') })) del.mutate(p.id, { onError: fb.error })
              }}
            >
              <Trash2 size={14} />
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
