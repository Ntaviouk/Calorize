import { useTranslation } from 'react-i18next'
import { useProfile } from '../api/hooks'

const LB = 2.2046226
const KJ = 4.184

/** Display helpers honouring the unit preferences stored on the profile. Values stored/sent stay metric. */
export function useUnits() {
  const { t } = useTranslation()
  const { data } = useProfile()
  const lb = data?.unit_weight === 'lb'
  const kj = data?.unit_energy === 'kj'
  return {
    lb,
    kj,
    wLabel: lb ? t('common.lb') : t('common.kg'),
    eLabel: kj ? t('common.kj') : t('common.kcal'),
    w: (kg: number) => (lb ? Math.round(kg * LB * 10) / 10 : Math.round(kg * 10) / 10),
    toKg: (v: number) => (lb ? Math.round((v / LB) * 10) / 10 : v),
    e: (kcal: number) => Math.round(kj ? kcal * KJ : kcal),
  }
}

export function fmtNum(n: number, digits = 1): string {
  return (Math.round(n * 10 ** digits) / 10 ** digits).toLocaleString('uk-UA', { maximumFractionDigits: digits }).replace(/ /g, '')
}
