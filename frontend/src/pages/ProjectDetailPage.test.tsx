import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ProjectVersionDetailResponse } from '../lib/api/types'
import { ProjectDetailPage } from './ProjectDetailPage'

const frontendRole = {
  id: 'role-frontend',
  code: 'FRONTEND_DEVELOPER',
  name: 'Frontend Developer',
}

const backendRole = {
  id: 'role-backend',
  code: 'BACKEND_DEVELOPER',
  name: 'Backend Developer',
}

const designerRole = {
  id: 'role-designer',
  code: 'PRODUCT_DESIGNER',
  name: 'Product Designer',
}

const reactStack = {
  id: 'stack-react',
  code: 'react-typescript-vite',
  name: 'React + TypeScript + Vite',
}

const djangoStack = {
  id: 'stack-django',
  code: 'django-drf',
  name: 'Django + Django REST Framework',
}

const firstSprint = {
  id: 'sprint-1',
  sequence: 1,
  title: 'API supplied Sprint',
  brief: 'A brief returned by the exact version API.',
  planned_start_offset_days: 0,
  planned_duration_days: 7,
  planned_end_offset_days: 7,
}

const sharedWorkItem = {
  id: 'work-shared',
  title: 'Shared API work',
  description: 'Coordinate the real shared increment.',
  position: 1,
  role: null,
  technology_stack: null,
  sprint_template: {
    id: firstSprint.id,
    sequence: firstSprint.sequence,
    title: firstSprint.title,
  },
}

const frontendWorkItem = {
  id: 'work-frontend',
  title: 'Selected role API work',
  description: 'Build the interface from the supplied contract.',
  position: 2,
  role: frontendRole,
  technology_stack: null,
  sprint_template: sharedWorkItem.sprint_template,
}

const backendWorkItem = {
  id: 'work-backend',
  title: 'Other role API work',
  description: 'This is not relevant to the selected role context.',
  position: 3,
  role: backendRole,
  technology_stack: null,
  sprint_template: sharedWorkItem.sprint_template,
}

function projectResponse(): ProjectVersionDetailResponse {
  return {
    project_template: {
      id: 'template-api-project',
      slug: 'api-project',
      name: 'API Project',
      level: { id: 'level-2', number: 2, name: 'Level 2' },
    },
    id: 'version-42',
    version_number: 4,
    summary: 'Summary returned by the exact version API.',
    full_description: 'شرح کامل پروژه از API. '.repeat(30),
    duration_weeks: 6,
    sprint_count: 2,
    weekly_effort_hours_min: 8,
    weekly_effort_hours_max: 12,
    participant_database: '',
    published_at: '2026-08-30T12:00:00Z',
    sprint_templates: [
      firstSprint,
      {
        id: 'sprint-2',
        sequence: 2,
        title: 'Second API Sprint',
        brief: 'Second brief from the API.',
        planned_start_offset_days: 7,
        planned_duration_days: 7,
        planned_end_offset_days: 14,
      },
    ],
    role_requirements: [
      {
        id: 'requirement-frontend',
        role: frontendRole,
        requires_stack: true,
        stack_policy: 'FIXED',
        context: 'Frontend context returned by the API.',
        configured_stacks: [reactStack],
        prerequisites: [
          {
            id: 'prerequisite-frontend',
            title: 'Frontend API prerequisite',
            description: 'Required frontend knowledge.',
            position: 1,
          },
        ],
      },
      {
        id: 'requirement-backend',
        role: backendRole,
        requires_stack: true,
        stack_policy: 'ALLOWLIST',
        context: 'Backend context returned by the API.',
        configured_stacks: [djangoStack],
        prerequisites: [
          {
            id: 'prerequisite-backend',
            title: 'Other role prerequisite',
            description: '',
            position: 1,
          },
        ],
      },
      {
        id: 'requirement-designer',
        role: designerRole,
        requires_stack: false,
        stack_policy: null,
        context: '',
        configured_stacks: [],
        prerequisites: [],
      },
    ],
    work_items: [sharedWorkItem, frontendWorkItem, backendWorkItem],
    role_context: {
      id: 'requirement-frontend',
      role: frontendRole,
      requires_stack: true,
      stack_policy: 'FIXED',
      context: 'Frontend context returned by the API.',
      compatible_stacks: [reactStack],
      auto_selected_stack: reactStack,
      selected_stack: reactStack,
      prerequisites: [
        {
          id: 'prerequisite-frontend',
          title: 'Frontend API prerequisite',
          description: 'Required frontend knowledge.',
          position: 1,
        },
      ],
      work_items: [frontendWorkItem],
    },
    shared_work_items: [sharedWorkItem],
  }
}

function jsonResponse(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function renderDetail(versionId = 'version-42') {
  return render(
    <MemoryRouter initialEntries={[`/projects/${versionId}`]}>
      <Routes>
        <Route
          path="/projects/:projectVersionId"
          element={<ProjectDetailPage />}
        />
      </Routes>
    </MemoryRouter>,
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.clearAllMocks()
})

describe('ProjectDetailPage', () => {
  it('uses the exact-version API and renders interactive API-backed sections', async () => {
    const user = userEvent.setup()
    const api = vi.fn(async (input: RequestInfo | URL) => {
      void input
      return jsonResponse(projectResponse())
    })
    vi.stubGlobal('fetch', api)

    renderDetail()

    expect(screen.getByRole('status')).toHaveTextContent(
      'در حال دریافت جزئیات نسخه پروژه...',
    )
    expect(
      await screen.findByRole('heading', { level: 1, name: 'API Project' }),
    ).toBeInTheDocument()
    expect(api).toHaveBeenCalledTimes(1)
    expect(api).toHaveBeenCalledWith(
      '/api/v1/project-versions/version-42/',
      expect.objectContaining({ method: 'GET', credentials: 'include' }),
    )
    expect(
      api.mock.calls.some(([url]) => String(url).includes('/api/v1/projects/version-42/')),
    ).toBe(false)

    expect(screen.getByText('8 تا 12 ساعت در هفته')).toBeInTheDocument()
    expect(screen.getByText('FIXED · ثابت')).toBeInTheDocument()
    expect(screen.getByText('ALLOWLIST · فهرست مجاز')).toBeInTheDocument()
    expect(screen.getByText('بدون استک فنی')).toBeInTheDocument()
    expect(screen.getByText('Frontend API prerequisite')).toBeInTheDocument()
    expect(screen.queryByText('Other role prerequisite')).not.toBeInTheDocument()

    const descriptionToggle = screen.getByRole('button', {
      name: 'مشاهده بیشتر',
    })
    expect(descriptionToggle).toHaveAttribute('aria-expanded', 'false')
    await user.click(descriptionToggle)
    expect(
      screen.getByRole('button', { name: 'مشاهده کمتر' }),
    ).toHaveAttribute('aria-expanded', 'true')

    const sprintTrigger = screen.getByRole('button', {
      name: /Sprint 1.*API supplied Sprint/,
    })
    expect(sprintTrigger).toHaveAttribute('aria-expanded', 'false')
    expect(screen.getByText('Shared API work')).not.toBeVisible()
    await user.click(sprintTrigger)
    expect(sprintTrigger).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Shared API work')).toBeInTheDocument()
    expect(screen.getByText('Selected role API work')).toBeInTheDocument()
    expect(screen.queryByText('Other role API work')).not.toBeInTheDocument()

    expect(screen.getByRole('link', { name: 'شرکت در پروژه' })).toHaveAttribute(
      'href',
      '/projects/version-42/stack-selection',
    )
  })

  it('links every section of the new frame to its API-backed content', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(projectResponse())))
    renderDetail()

    await screen.findByRole('heading', { level: 1, name: 'API Project' })
    const navigation = screen.getByRole('navigation', { name: 'بخش‌های اطلاعات پروژه' })
    for (const [label, target] of [
      ['توضیح پروژه', 'project-description'],
      ['سر فصل ها', 'project-sprints'],
      ['ابزار ها', 'project-stacks'],
      ['اعضای تیم', 'project-roles'],
    ]) {
      expect(within(navigation).getByRole('link', { name: label })).toHaveAttribute('href', `#${target}`)
      expect(document.getElementById(target)).toBeInTheDocument()
    }

    const team = screen.getByRole('region', { name: 'نقش‌های موردنیاز تیم' })
    expect(within(team).getAllByRole('listitem')).toHaveLength(3)
    for (const role of [frontendRole, backendRole, designerRole]) {
      expect(within(team).getByText(role.name, { selector: 'li > span' })).toBeVisible()
    }
    expect(within(team).getByRole('link', { name: 'شرکت در پروژه' })).toHaveAttribute(
      'href', '/projects/version-42/stack-selection',
    )
  })

  it.each([
    [frontendRole, 'peep-sunglasses.svg'],
    [backendRole, 'peep-bangs.svg'],
    [designerRole, 'peep-shrug.svg'],
  ])('uses the API selected role for its card and participation copy (%s)', async (role, asset) => {
    const response = projectResponse()
    response.role_context = {
      ...response.role_context!,
      role: { ...role, name: `API ${role.name}` },
    }
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(response)))
    renderDetail()

    const card = await screen.findByRole('complementary', { name: 'نقش شما' })
    expect(within(card).getByText(`API ${role.name}`)).toBeVisible()
    expect(card.querySelector('img')).toHaveAttribute('src', expect.stringContaining(asset))
    expect(screen.getByText('شرکت در پروژه به عنوان')).toHaveTextContent(`API ${role.name}`)
    expect(screen.queryByText('full-stack developer')).not.toBeInTheDocument()
  })

  it('does not invent a selected role when the API returns no role context', async () => {
    const response = projectResponse()
    response.role_context = null
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(response)))
    renderDetail()

    const card = await screen.findByRole('complementary', { name: 'نقش شما' })
    expect(within(card).getByText('هنوز نقشی انتخاب نشده است.')).toBeVisible()
    expect(card.querySelector('img')).toBeNull()
    expect(screen.getByRole('link', { name: 'شرکت در پروژه' })).toHaveAttribute(
      'href', '/projects/version-42/stack-selection',
    )
  })

  it('previews three actual sprints and reveals the rest without losing their role-specific content', async () => {
    const response = projectResponse()
    response.sprint_templates = Array.from({ length: 6 }, (_, index) => ({
      ...firstSprint,
      id: `sprint-${index + 1}`,
      sequence: index + 1,
      title: `API Sprint ${index + 1}`,
      brief: `API brief ${index + 1}`,
    }))
    response.sprint_count = 6
    response.role_context!.work_items.push({
      ...frontendWorkItem,
      id: 'fourth-role-work',
      title: 'Fourth sprint role work',
      sprint_template: response.sprint_templates[3],
    })
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(response)))
    const user = userEvent.setup()
    renderDetail()

    const sprints = await screen.findByRole('region', { name: 'سر فصل ها' })
    expect(within(sprints).getAllByRole('button', { name: /^Sprint/ })).toHaveLength(3)
    expect(within(sprints).queryByText('API Sprint 4')).not.toBeInTheDocument()
    await user.click(within(sprints).getByRole('button', { name: 'مشاهده بیشتر' }))
    expect(within(sprints).getAllByRole('button', { name: /^Sprint/ })).toHaveLength(6)
    expect(within(sprints).getByText('API brief 6')).toBeVisible()
    await user.click(within(sprints).getByRole('button', { name: /Sprint 4.*API Sprint 4/ }))
    expect(within(sprints).getByText('Fourth sprint role work')).toBeVisible()
    await user.click(within(sprints).getByRole('button', { name: 'مشاهده کمتر' }))
    expect(within(sprints).getAllByRole('button', { name: /^Sprint/ })).toHaveLength(3)
  })

  it('uses compatible OPEN stacks, the selected stack and participant database from the same API', async () => {
    const response = projectResponse()
    const suppliedStack = { id: 'open-stack', code: 'api-open', name: 'API Compatible Stack' }
    response.role_requirements[0].stack_policy = 'OPEN'
    response.role_requirements[0].configured_stacks = [reactStack]
    response.role_context!.stack_policy = 'OPEN'
    response.role_context!.compatible_stacks = [suppliedStack]
    response.role_context!.selected_stack = suppliedStack
    response.participant_database = 'API Database'
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(response)))
    renderDetail()

    const tools = await screen.findByRole('region', { name: 'ابزار ها' })
    expect(within(tools).getAllByText('API Compatible Stack')).toHaveLength(2)
    expect(within(tools).queryByText(reactStack.name)).not.toBeInTheDocument()
    expect(within(tools).getByText('API Database')).toBeVisible()
  })

  it('shows the unpublished/not-found state for a 404 response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        jsonResponse({ detail: 'Published project version not found.' }, 404),
      ),
    )

    renderDetail('missing-version')

    expect(
      await screen.findByRole('heading', {
        name: 'این نسخه پروژه در دسترس نیست',
      }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'تلاش دوباره' })).not.toBeInTheDocument()
  })

  it('shows an API error and retries the same exact-version request', async () => {
    const user = userEvent.setup()
    const api = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ detail: 'Temporary outage.' }, 503))
      .mockResolvedValueOnce(jsonResponse(projectResponse()))
    vi.stubGlobal('fetch', api)

    renderDetail()

    expect(
      await screen.findByRole('heading', {
        name: 'دریافت جزئیات پروژه ممکن نشد',
      }),
    ).toBeInTheDocument()
    expect(screen.getByText('Temporary outage.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'تلاش دوباره' }))
    expect(
      await screen.findByRole('heading', { level: 1, name: 'API Project' }),
    ).toBeInTheDocument()
    expect(api).toHaveBeenCalledTimes(2)
  })

  it('renders explicit empty states when optional API content is absent', async () => {
    const response = projectResponse()
    response.full_description = ''
    response.sprint_templates = []
    response.role_requirements = []
    response.work_items = []
    response.role_context = null
    response.shared_work_items = []
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(response)))

    renderDetail()

    expect(
      await screen.findByRole('heading', { name: 'توضیح کامل ثبت نشده است' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Sprint ثبت نشده است' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'سیاست استک ثبت نشده است' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'نقشی ثبت نشده است' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'پیش‌نیازی ثبت نشده است' })).toBeInTheDocument()
  })
})
