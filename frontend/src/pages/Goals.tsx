import { ActivityCards, BasicsCard, DirectionSection, NumbersCards, PlanCard, UnitsCard, WaterGoal, useAutosave, useGoToMeasurements } from '../features/goals/GoalParts'
import { useProfile } from '../api/hooks'
import { Skeleton } from '../components/ui'

export default function GoalsPage() {
  const autosave = useAutosave()
  const goMeasure = useGoToMeasurements()
  const { isLoading } = useProfile()
  if (isLoading)
    return (
      <div className="space-y-4">
        <Skeleton className="h-64" />
        <Skeleton className="h-40" />
      </div>
    )
  return (
    <div className="pb-6">
      <PlanCard autosave={autosave} />
      <DirectionSection autosave={autosave} />
      <BasicsCard autosave={autosave} />
      <UnitsCard autosave={autosave} />
      <ActivityCards autosave={autosave} />
      <WaterGoal autosave={autosave} />
      <NumbersCards onAddMeasures={goMeasure} />
    </div>
  )
}
