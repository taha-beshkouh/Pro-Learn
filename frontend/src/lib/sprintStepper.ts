import type { SprintRunState } from './api/types'

export type SprintMarker = 'check' | 'flag' | 'cross' | 'ellipsis' | 'lock'

export type SprintStepTone =
  | 'success'
  | 'current'
  | 'danger'
  | 'review'
  | 'submitted'
  | 'locked'

export type SprintStepVisual = {
  marker: SprintMarker
  tone: SprintStepTone
  label: string
  wide: boolean
}

// Frame 1015 art uses تایید شده, رد شده, درحال بررسی, and a gray flag.
// Those words are not extra sprint states. The markers map onto the backend
// enum, and the visible label stays the real state name:
// green check = COMPLETED, red cross = CHANGES_REQUESTED,
// teal ellipsis = UNDER_REVIEW (and the closest treatment for SUBMITTED),
// gray flag = ACTIVE, lock = LOCKED.
const visuals: Record<SprintRunState, SprintStepVisual> = {
  COMPLETED: {
    marker: 'check',
    tone: 'success',
    label: 'تکمیل‌شده',
    wide: true,
  },
  ACTIVE: {
    marker: 'flag',
    tone: 'current',
    label: 'فعال',
    wide: true,
  },
  CHANGES_REQUESTED: {
    marker: 'cross',
    tone: 'danger',
    label: 'نیازمند اصلاح',
    wide: true,
  },
  UNDER_REVIEW: {
    marker: 'ellipsis',
    tone: 'review',
    label: 'در حال بررسی',
    wide: true,
  },
  SUBMITTED: {
    marker: 'ellipsis',
    tone: 'submitted',
    label: 'ارسال‌شده',
    wide: true,
  },
  LOCKED: {
    marker: 'lock',
    tone: 'locked',
    label: 'قفل‌شده',
    wide: false,
  },
}

export function sprintStepVisual(state: string): SprintStepVisual {
  if (Object.prototype.hasOwnProperty.call(visuals, state)) {
    return visuals[state as SprintRunState]
  }
  return {
    marker: 'lock',
    tone: 'locked',
    label: 'وضعیت نامشخص',
    wide: false,
  }
}

export function sprintConnector(state: string): 'complete' | 'pending' {
  return state === 'COMPLETED' ? 'complete' : 'pending'
}
