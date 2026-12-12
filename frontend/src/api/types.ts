export type Locale = 'uk' | 'en'
export type Theme = 'dark' | 'light'
export type Goal = 'lose' | 'maintain' | 'gain' | 'muscle'
export type Pace = 'calm' | 'confident' | 'fast'

export type AiProvider = 'anthropic' | 'gemini'

export interface AiModel {
  id: string
  label: string
  description: string
  price_hint: string
  recommended: boolean
}

export interface Me {
  id: number
  name: string
  email: string
  locale: Locale
  timezone: string
  registered_at: string
  has_api_key: boolean
  api_key_hint: string | null
  ai_provider: AiProvider | null
  ai_model: string | null
  providers: Record<AiProvider, { has_key: boolean; hint: string | null }>
  onboarding: { has_api_key: boolean; has_profile: boolean; has_goal: boolean; onboarded: boolean }
}

export interface Profile {
  sex: 'male' | 'female' | null
  growth_cm: number | null
  birthday_date: string | null
  activity_coefficient: number | null
  goal: Goal | null
  pace: Pace | null
  kcal_adjustment: number | null
  kcal_per_day: number | null
  custom_kcal_per_day: number | null
  target_kg: number | null
  is_maintaining: boolean
  is_recomposing: boolean
  custom_protein_g: number | null
  custom_fat_g: number | null
  custom_carb_g: number | null
  water_goal_ml: number | null
  water_portions: number[] | null
  unit_weight: string | null
  unit_portion: string | null
  unit_length: string | null
  unit_volume: string | null
  unit_energy: string | null
  theme: Theme | null
  current_weight_kg: number | null
  onboarded_at?: string | null
}

export interface PaceOption {
  key: Pace
  kcal: number
  kg_per_month: number
}

export interface Plan {
  bmr: number | null
  tdee: number | null
  kcal_per_day: number | null
  kcal_is_custom: boolean
  protein_g: number | null
  fat_g: number | null
  carb_g: number | null
  bmi: number | null
  bmi_category: string | null
  body_fat_pct: number | null
  body_fat_missing: string[]
  current_weight_kg: number | null
  target_kg: number | null
  goal: Goal | null
  pace: Pace | null
  weeks_to_goal: number | null
  goal_date: string | null
  pace_options: PaceOption[]
  water_goal_ml: number | null
  profile_completeness_pct: number
}

export interface Nutrients {
  calories: number
  proteins: number
  fats: number
  carbohydrates: number
  fiber: number
  sugar: number
  added_sugar: number
  sodium: number
  saturated_fat: number
}

export interface Entry extends Nutrients {
  id: number
  date: string
  meal: number
  product_id: number | null
  product: string
  category: string | null
  approximate: boolean
  is_drink: boolean
  grams: number
}

export interface WaterState {
  water_ml: number
  drinks_ml: number
  total_ml: number
  goal_ml: number
  portions: number[]
}

export interface Activity {
  id: number
  date: string
  logged_at: string
  activity_type: string
  duration_minutes: number
  kcal_burned: number
  source: string
  notes: string | null
  met: number
}

export interface Diary {
  date: string
  goal: { kcal: number; protein: number; fat: number; carb: number }
  totals: Nutrients
  meals: Record<'1' | '2' | '3' | '4', Entry[]>
  water: WaterState
  activities: Activity[]
  burned_kcal: number
  weight_kg: number | null
}

export interface WeekDay {
  date: string
  calories: number
  has_entries: boolean
}

export interface Product {
  id: number
  title: string
  title_en: string | null
  brand: string | null
  barcode: string | null
  category: string | null
  is_drink: boolean
  default_portion_g: number | null
  source: string
  estimated?: boolean
  source_url?: string | null
  is_mine: boolean
  per100: Nutrients
}

/** What we know about an unknown barcode (from Open Food Facts) to prefill the create / label-photo flow. */
export interface BarcodeHint {
  title: string | null
  brand: string | null
  category: string | null
  is_drink: boolean
  quantity?: string | null
}

export interface ProductInput {
  title: string
  barcode?: string | null
  brand?: string | null
  category?: string | null
  is_drink?: boolean
  default_portion_g?: number | null
  per100: Partial<Nutrients>
}

export interface WaterLog {
  id: number
  date: string
  logged_at: string
  ml: number
}
export interface WaterDay {
  logs: WaterLog[]
  water_ml: number
  drinks_ml: number
  total_ml: number
  goal_ml: number
}

export interface WeightLog {
  date: string
  kg: number
  source?: string
}

export const MEASURE_FIELDS = [
  'chest',
  'waist_narrowest',
  'waist_navel',
  'belly_widest',
  'hips',
  'right_thigh',
  'left_thigh',
  'wrist',
  'neck',
  'biceps',
] as const
export type MeasureField = (typeof MEASURE_FIELDS)[number]
export type Measurement = { id: number; date: string } & Record<MeasureField, number | null>

export interface ActivityType {
  key: string
  met: number
  label_uk: string
  label_en: string
  icon: string
}

export interface Peptide {
  id: number
  logged_at: string
  drug: string
  dose_mg: number | null
  notes: string | null
}

export interface StatsDay {
  date: string
  calories: number
  proteins: number
  fats: number
  carbohydrates: number
  water_ml: number
  burned_kcal: number
}
export interface Stats {
  days: StatsDay[]
  weight: WeightLog[]
  averages: { calories: number; proteins: number; fats: number; carbohydrates: number }
  goal_kcal: number
}

export interface NotifPrefs {
  water_enabled: boolean
  interval_minutes: number
  start_hour: number
  end_hour: number
}

export interface ChatAction {
  type: string
  label: string
  date?: string
  meal?: number
  count?: number
}
export interface ChatMessage {
  id: number
  role: 'user' | 'assistant'
  text: string
  image_url: string | null
  image_urls: string[]
  actions: ChatAction[]
  created_at: string
}
export interface ChatResponse {
  messages: ChatMessage[]
  changed: string[]
}

export interface MemoryFact {
  id: number
  fact: string
  created_at: string
}
