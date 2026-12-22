import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AuthContext, type AuthContextValue } from '../auth/AuthContext'
import { appRoutes } from '../app/router'
import type {
  ProjectRunDashboardResponse,
  ProjectVersionDetailResponse,
  SprintRunResponse,
  SprintRunState,
  TeamMemberSnapshot,
} from '../lib/api/types'

const projectDeadline = '2026-10-21T08:30:00Z'

const role = {
  id: 'role-backend-api',
  code: 'BACKEND_DEVELOPER',
  name: 'Backend Runtime API',
}

const stack = {
  id: 'stack-runtime-api',
  code: 'django-drf-runtime',
  name: 'Django Runtime API',
}

const membership: TeamMemberSnapshot = {
  id: 'membership-current-api',
  user: { id: 'user-current', email: 'current-runtime@example.test' },
  role,
  technology_stack: stack,
  ended_at: null,
}

function sprint(
  sequence: number,
  state: SprintRunState,
): SprintRunResponse {
  return {
    id: `sprint-run-${sequence}-api`,
    sprint_template_id: `sprint-template-${sequence}-api`,
    sequence,
    title: `Sprint title ${sequence} from API`,
    brief: `Sprint brief ${sequence} from API`,
    state,
    planned_start_at: '2026-09-09T08:30:00Z',
    planned_end_at: '2026-09-16T08:30:00Z',
    opened_at: state === 'LOCKED' ? null : '2026-09-16T08:30:00Z',
    completed_at: state === 'COMPLETED' ? '2026-09-15T12:00:00Z' : null,
    designated_submitter: null,
  }
}

const sprintRows: Array<[number, SprintRunState]> = [
  [1, 'COMPLETED'],
  [2, 'ACTIVE'],
  [3, 'SUBMITTED'],
  [4, 'UNDER_REVIEW'],
  [5, 'CHANGES_REQUESTED'],
  [6, 'LOCKED'],
]

function dashboard(): ProjectRunDashboardResponse {
  const sprints = sprintRows.map(([sequence, state]) => sprint(sequence, state))
  return {
    id: 'project-run-api',
    project: {
      id: 'project-template-api',
      name: 'Project name from Dashboard API',
      version_id: 'project-version-api',
      version_number: 7,
      summary: 'ProjectRun summary from API only.',
    },
    state: 'ACTIVE',
    started_at: '2026-09-09T08:30:00Z',
    deadline_at: projectDeadline,
    ended_at: null,
    membership,
    current_sprint: sprints[1],
    deadline: projectDeadline,
    team: [membership],
    next_action: 'SUBMIT_SPRINT',
  }
}

function projectVersion(): ProjectVersionDetailResponse {
  return {
    project_template: {
      id: 'project-template-api',
      slug: 'project-from-api',
      name: 'Project name from Dashboard API',
      level: { id: 'level-api', number: 2, name: 'Level API Two' },
    },
    id: 'project-version-api',
    version_number: 7,
    summary: 'Exact version summary',
    full_description: 'Exact version description',
    duration_weeks: 6,
    sprint_count: 6,
    weekly_effort_hours_min: 8,
    weekly_effort_hours_max: 12,
    participant_database: 'PostgreSQL',
    published_at: '2026-09-01T00:00:00Z',
    sprint_templates: [],
    role_requirements: [],
    work_items: [],
    role_context: null,
    shared_work_items: [],
  }
}

function jsonResponse(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function installApi({ emptyProject = false } = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = new URL(String(input), 'http://frontend.test')
    if (url.pathname === '/api/v1/project-runs/me/dashboard/') {
      if (emptyProject) return jsonResponse({ detail: 'No active project.' }, 404)
      return jsonResponse(dashboard())
    }
    if (url.pathname === '/api/v1/project-runs/me/sprints/') {
      return jsonResponse(sprintRows.map(([sequence, state]) => sprint(sequence, state)))
    }
    if (url.pathname === '/api/v1/project-versions/project-version-api/') {
      return jsonResponse(projectVersion())
    }
    if (url.pathname === '/api/v1/project-runs/me/workspace/') {
      return jsonResponse({ detail: 'No workspace.' }, 404)
    }
    if (url.pathname === '/api/v1/ready-checks/me/') {
      return jsonResponse([])
    }
    return jsonResponse({ detail: `Unexpected endpoint: ${url.pathname}` }, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function renderAt(path: string) {
  const auth: AuthContextValue = {
    status: 'authenticated',
    user: { id: membership.user.id, email: membership.user.email },
    error: null,
    refreshSession: vi.fn(async () => undefined),
    logout: vi.fn(async () => undefined),
    authenticate: vi.fn(async () => undefined),
  }
  const router = createMemoryRouter(appRoutes, { initialEntries: [path] })
  render(
    <AuthContext.Provider value={auth}>
      <RouterProvider router={router} />
    </AuthContext.Provider>,
  )
  return router
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('profile area', () => {
  it('expands the collapsed sidebar when the profile circle is clicked', async () => {
    installApi()
    const user = userEvent.setup()
    renderAt('/profile')

    const circle = screen.getByRole('button', { name: 'گسترش سایدبار' })
    expect(circle).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByText('پروفایل')).not.toBeInTheDocument()

    await user.hover(circle)
    await user.click(circle)

    expect(screen.getByText('پروفایل')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'جمع کردن سایدبار' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'گسترش سایدبار' })).not.toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'بخش‌های پروفایل' })
    expect(within(nav).getByRole('link', { name: 'پروژه های فعلی' })).toBeInTheDocument()
    expect(within(nav).getByText('پروژه های فعلی')).toBeInTheDocument()
    expect(within(nav).getByText('work space')).toBeInTheDocument()
    expect(within(nav).getByText('ready check')).toBeInTheDocument()
  })

  it('renders sprint markers from dashboard API states', async () => {
    installApi()
    renderAt('/profile')

    expect(
      await screen.findByRole('heading', { name: 'Project name from Dashboard API' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Level API Two')).toBeInTheDocument()
    expect(screen.getByText('۶ هفته')).toBeInTheDocument()
    expect(screen.getByText('زمان کل پروژه')).toBeInTheDocument()
    expect(screen.getByText('ProjectRun summary from API only.')).toBeInTheDocument()
    expect(screen.getByText('نقش شما در این پروژه: Backend Runtime API')).toBeInTheDocument()
    expect(document.querySelector(`time[datetime="${projectDeadline}"]`)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /تغییر نقش/ })).not.toBeInTheDocument()
    expect(screen.queryByText('Recent Activity')).not.toBeInTheDocument()
    expect(screen.queryByText('تایید شده')).not.toBeInTheDocument()
    expect(screen.queryByText('رد شده')).not.toBeInTheDocument()

    const completed = screen.getByRole('listitem', { name: /Sprint title 1 from API/ })
    const active = screen.getByRole('listitem', { name: /Sprint title 2 from API/ })
    const submitted = screen.getByRole('listitem', { name: /Sprint title 3 from API/ })
    const review = screen.getByRole('listitem', { name: /Sprint title 4 from API/ })
    const changes = screen.getByRole('listitem', { name: /Sprint title 5 from API/ })
    const locked = screen.getByRole('listitem', { name: /Sprint title 6 from API/ })

    expect(completed).toHaveAttribute('data-state', 'COMPLETED')
    expect(completed.querySelector('[data-marker="check"]')).toBeTruthy()
    expect(completed).toHaveTextContent('تکمیل‌شده')
    expect(completed.querySelector('[data-connector="complete"]')).toBeTruthy()

    expect(active).toHaveAttribute('data-state', 'ACTIVE')
    expect(active.querySelector('[data-marker="flag"]')).toBeTruthy()
    expect(active).toHaveTextContent('فعال')
    expect(active).toHaveTextContent('اسپرینت فعلی')

    expect(submitted.querySelector('[data-marker="ellipsis"]')).toBeTruthy()
    expect(submitted).toHaveTextContent('ارسال‌شده')
    expect(review).toHaveAttribute('data-state', 'UNDER_REVIEW')
    expect(review.querySelector('[data-marker="ellipsis"]')).toBeTruthy()
    expect(review).toHaveTextContent('در حال بررسی')

    expect(changes.querySelector('[data-marker="cross"]')).toBeTruthy()
    expect(changes).toHaveTextContent('نیازمند اصلاح')

    expect(locked.querySelector('[data-marker="lock"]')).toBeTruthy()
    expect(locked).toHaveTextContent('قفل‌شده')
    expect(locked.querySelector('[data-connector]')).toBeNull()
  })

  it('keeps an honest empty state when there is no active ProjectRun', async () => {
    installApi({ emptyProject: true })
    renderAt('/profile')

    expect(
      await screen.findByRole('heading', { name: 'ProjectRun فعالی ندارید' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'وضعیت اسپرینت‌ها' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'گسترش سایدبار' })).toBeInTheDocument()
  })

  it('shows Workspace and Ready Check in place and keeps the sidebar', async () => {
    installApi()
    const user = userEvent.setup()
    const router = renderAt('/profile')

    await user.click(screen.getByRole('button', { name: 'گسترش سایدبار' }))
    const nav = screen.getByRole('navigation', { name: 'بخش‌های پروفایل' })
    await user.click(within(nav).getByRole('link', { name: 'work space' }))

    expect(
      await screen.findByRole('heading', {
        name: 'ProjectRun فعالی برای Workspace ندارید',
      }),
    ).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/profile/workspace')
    expect(screen.getByRole('button', { name: 'جمع کردن سایدبار' })).toBeInTheDocument()

    await user.click(within(nav).getByRole('link', { name: 'ready check' }))

    expect(
      await screen.findByRole('heading', { name: 'پروژه شروع شده است' }),
    ).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/profile/ready-check')
    expect(screen.getByRole('button', { name: 'جمع کردن سایدبار' })).toBeInTheDocument()
    expect(screen.getByText('پروفایل')).toBeInTheDocument()
  })

  it('opens the old workspace path inside the profile shell', async () => {
    installApi()
    const router = renderAt('/workspace')

    expect(
      await screen.findByRole('heading', {
        name: 'ProjectRun فعالی برای Workspace ندارید',
      }),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'گسترش سایدبار' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/profile/workspace')
  })
})