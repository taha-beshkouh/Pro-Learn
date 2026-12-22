import type { DashboardSprintView } from '../../lib/dashboardView'
import { sprintConnector, sprintStepVisual } from '../../lib/sprintStepper'

const numberFormatter = new Intl.NumberFormat('fa-IR')

function CheckIcon() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
      <path
        d="M5 12.5 10 17.5 19 7"
        fill="none"
        stroke="white"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function CrossIcon() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
      <path
        d="M7 7l10 10M17 7 7 17"
        fill="none"
        stroke="white"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
    </svg>
  )
}

function EllipsisIcon() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="6" cy="12" r="1.6" fill="white" />
      <circle cx="12" cy="12" r="1.6" fill="white" />
      <circle cx="18" cy="12" r="1.6" fill="white" />
    </svg>
  )
}

function FlagIcon() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
      <path
        d="M7 3.5v17"
        fill="none"
        stroke="white"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      <path d="M7 4.5h10.2L14.8 8.2 17.2 12H7z" fill="white" />
    </svg>
  )
}

function LockIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
      <rect
        x="6"
        y="11"
        width="12"
        height="9"
        rx="1.5"
        fill="none"
        stroke="white"
        strokeWidth="1.6"
      />
      <path
        d="M8.5 11V8.2a3.5 3.5 0 0 1 7 0V11"
        fill="none"
        stroke="white"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  )
}

function MarkerIcon({ marker }: { marker: string }) {
  if (marker === 'check') return <CheckIcon />
  if (marker === 'cross') return <CrossIcon />
  if (marker === 'ellipsis') return <EllipsisIcon />
  if (marker === 'flag') return <FlagIcon />
  return <LockIcon />
}

type SprintStepperProps = {
  sprints: DashboardSprintView[]
}

export function SprintStepper({ sprints }: SprintStepperProps) {
  if (sprints.length === 0) {
    return <p className="profile-sprint-empty">اسپرینتی در پاسخ سرور نیست.</p>
  }

  return (
    <ol className="profile-steps" aria-label="وضعیت اسپرینت‌ها">
      {sprints.map((sprint, index) => {
        const visual = sprintStepVisual(sprint.state)
        const isLast = index === sprints.length - 1
        return (
          <li
            key={sprint.id}
            className="profile-step"
            data-state={sprint.state}
            aria-current={sprint.isCurrent ? 'step' : undefined}
            aria-label={`${sprint.title}: ${visual.label}`}
          >
            <div className="profile-step__track">
              <div
                className={
                  visual.wide
                    ? `profile-step__marker profile-step__marker--wide profile-step__marker--${visual.tone}`
                    : `profile-step__marker profile-step__marker--${visual.tone}`
                }
                data-marker={visual.marker}
              >
                <MarkerIcon marker={visual.marker} />
              </div>
              {isLast ? null : (
                <span
                  className={`profile-step__connector profile-step__connector--${sprintConnector(sprint.state)}`}
                  data-connector={sprintConnector(sprint.state)}
                  aria-hidden="true"
                />
              )}
            </div>
            <span className="profile-step__name">
              اسپرینت {numberFormatter.format(sprint.sequence)}
            </span>
            <span className={`profile-step__status profile-step__status--${visual.tone}`}>
              {visual.label}
            </span>
            {sprint.isCurrent && sprint.state === 'ACTIVE' ? (
              <span className="profile-step__current">اسپرینت فعلی</span>
            ) : null}
          </li>
        )
      })}
    </ol>
  )
}
