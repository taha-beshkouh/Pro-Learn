import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, MemoryRouter, RouterProvider } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { appRoutes } from '../app/router'
import { AuthContext, type AuthContextValue } from '../auth/AuthContext'
import type {
  ProfileLinkResponse,
  ProfileLinkType,
  UserProfileResponse,
  UserSkillResponse,
} from '../lib/api/types'
import { ProfileSetupPage } from './ProfileSetupPage'

const role = {
  id: 'role-from-api',
  code: 'BACKEND_DEVELOPER',
  name: 'Backend Developer From API',
}

const djangoStack = {
  id: 'stack-django',
  code: 'django-drf',
  name: 'Django API',
}

const reactStack = {
  id: 'stack-react',
  code: 'react-typescript-vite',
  name: 'React API',
}

function profile(overrides: Partial<UserProfileResponse> = {}): UserProfileResponse {
  return {
    id: 'profile-from-api',
    email: 'profile-from-api@example.test',
    display_name: 'نام نمایشی از API',
    github_username: 'octocat-from-api',
    selected_role: role,
    timezone: 'Asia/Tehran',
    language: 'fa',
    interests: ['Django'],
    links: [
      {
        id: 'link-1',
        link_type: 'PROFILE',
        url: 'https://example.com/existing',
        label: 'Existing from API',
        position: 1,
      },
    ],
    skills: [{ id: 'skill-django', technology_stack: djangoStack }],
    ...overrides,
  }
}

function jsonResponse(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

type HttpFailure = { status: number; data: unknown }
type Failure = HttpFailure | 'network'

function isHttpFailure(failure: Failure): failure is HttpFailure {
  return failure !== 'network'
}

function installApi({
  initial = profile(),
  profileFailure,
  stacksFailure,
  patchFailure,
  linkFailure,
  skillFailure,
  failRefresh = false,
}: {
  initial?: UserProfileResponse
  profileFailure?: Failure
  stacksFailure?: Failure
  patchFailure?: Failure
  linkFailure?: Failure
  skillFailure?: Failure
  failRefresh?: boolean
} = {}) {
  let current = structuredClone(initial)
  let profileReads = 0
  let stackReads = 0
  const fetchMock = vi.fn(async (input: RequestInfo | URL, request?: RequestInit) => {
    const url = new URL(String(input), 'http://frontend.test')
    const method = (request?.method ?? 'GET').toUpperCase()
    const body = request?.body ? JSON.parse(String(request.body)) as Record<string, unknown> : null

    if (url.pathname === '/api/v1/auth/csrf/' && method === 'GET') {
      return jsonResponse({ csrfToken: 'csrf-token' })
    }

    if (url.pathname === '/api/v1/profile/' && method === 'GET') {
      profileReads += 1
      if (profileReads === 1 && profileFailure === 'network') throw new TypeError('offline')
      if (profileReads === 1 && profileFailure && isHttpFailure(profileFailure)) {
        return jsonResponse(profileFailure.data, profileFailure.status)
      }
      if (profileReads > 1 && failRefresh) throw new TypeError('refresh failed')
      return jsonResponse(current)
    }

    if (url.pathname === '/api/v1/technology-stacks/' && method === 'GET') {
      stackReads += 1
      if (stacksFailure === 'network') throw new TypeError('offline')
      if (stacksFailure && stackReads === 1 && isHttpFailure(stacksFailure)) {
        return jsonResponse(stacksFailure.data, stacksFailure.status)
      }
      return jsonResponse([djangoStack, reactStack])
    }

    if (url.pathname === '/api/v1/profile/' && method === 'PATCH') {
      if (patchFailure === 'network') throw new TypeError('offline')
      if (patchFailure && isHttpFailure(patchFailure)) {
        return jsonResponse(patchFailure.data, patchFailure.status)
      }
      current = {
        ...current,
        display_name: String(body?.display_name ?? ''),
        timezone: String(body?.timezone ?? ''),
        language: String(body?.language ?? ''),
        interests: Array.isArray(body?.interests) ? body.interests.map(String) : [],
      }
      return jsonResponse(current)
    }

    if (url.pathname === '/api/v1/profile/links/' && method === 'POST') {
      if (linkFailure && isHttpFailure(linkFailure)) {
        return jsonResponse(linkFailure.data, linkFailure.status)
      }
      const created: ProfileLinkResponse = {
        id: 'link-created',
        link_type: String(body?.link_type) as ProfileLinkType,
        url: String(body?.url),
        label: String(body?.label ?? ''),
        position: Number(body?.position ?? 0),
      }
      current = { ...current, links: [...current.links, created] }
      return jsonResponse(created, 201)
    }

    if (url.pathname.startsWith('/api/v1/profile/links/') && method === 'PATCH') {
      const linkId = url.pathname.split('/').filter(Boolean).at(-1)
      current = {
        ...current,
        links: current.links.map((link) =>
          link.id === linkId ? { ...link, ...body } : link,
        ),
      }
      const updated = current.links.find((link) => link.id === linkId)
      return jsonResponse(updated)
    }

    if (url.pathname.startsWith('/api/v1/profile/links/') && method === 'DELETE') {
      const linkId = url.pathname.split('/').filter(Boolean).at(-1)
      current = { ...current, links: current.links.filter((link) => link.id !== linkId) }
      return new Response(null, { status: 204 })
    }

    if (url.pathname === '/api/v1/profile/skills/' && method === 'POST') {
      if (skillFailure && isHttpFailure(skillFailure)) {
        return jsonResponse(skillFailure.data, skillFailure.status)
      }
      const stack = [djangoStack, reactStack].find((item) => item.id === body?.technology_stack_id)
      if (!stack) throw new Error('Unknown stack in test fixture.')
      const created: UserSkillResponse = { id: 'skill-created', technology_stack: stack }
      current = { ...current, skills: [...current.skills, created] }
      return jsonResponse(created, 201)
    }

    if (url.pathname.startsWith('/api/v1/profile/skills/') && method === 'DELETE') {
      const skillId = url.pathname.split('/').filter(Boolean).at(-1)
      current = {
        ...current,
        skills: current.skills.filter((skill) => skill.id !== skillId),
      }
      return new Response(null, { status: 204 })
    }

    throw new Error(`Unexpected request: ${method} ${url.pathname}`)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function callsFor(fetchMock: ReturnType<typeof vi.fn>, path: string, method = 'GET') {
  return fetchMock.mock.calls.filter(([input, request]) => {
    const url = new URL(String(input), 'http://frontend.test')
    const actual = String((request as RequestInit | undefined)?.method ?? 'GET').toUpperCase()
    return url.pathname === path && actual === method
  })
}

function bodyOf(call: unknown[]) {
  return JSON.parse(String((call[1] as RequestInit).body)) as Record<string, unknown>
}

function renderPage(refreshSession = vi.fn(async () => undefined)) {
  const auth: AuthContextValue = {
    status: 'authenticated',
    user: { id: 'session-user', email: 'session-user@example.test' },
    error: null,
    refreshSession,
    logout: vi.fn(async () => undefined),
    authenticate: vi.fn(async () => undefined),
  }
  return {
    refreshSession,
    ...render(
      <AuthContext.Provider value={auth}>
        <MemoryRouter>
          <ProfileSetupPage />
        </MemoryRouter>
      </AuthContext.Provider>,
    ),
  }
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('profile setup', () => {
  it('shows the API profile and does not edit role or GitHub', async () => {
    const fetchMock = installApi()
    renderPage()

    expect(await screen.findByDisplayValue('نام نمایشی از API')).toBeInTheDocument()
    expect(screen.getByText('profile-from-api@example.test')).toBeInTheDocument()
    expect(screen.getByText('Backend Developer From API')).toBeInTheDocument()
    expect(screen.getByText('octocat-from-api')).toBeInTheDocument()
    expect(screen.getByText('https://example.com/existing')).toBeInTheDocument()
    expect(screen.getByText('Django API')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'انتخاب نقش از صفحه اصلی' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /تغییر نقش/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('textbox', { name: /GitHub/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: 'نقش' })).not.toBeInTheDocument()
    expect(callsFor(fetchMock, '/api/v1/profile/select-role/', 'POST')).toHaveLength(0)
    const profileGet = callsFor(fetchMock, '/api/v1/profile/')[0]?.[1] as RequestInit
    expect(profileGet.credentials).toBe('include')
  })

  it('links home when the API has no role or GitHub username', async () => {
    installApi({
      initial: profile({ selected_role: null, github_username: null }),
    })
    renderPage()

    expect(await screen.findByRole('link', { name: 'انتخاب نقش از صفحه اصلی' })).toHaveAttribute('href', '/')
    expect(screen.getByText('هنوز ثبت نشده است.')).toBeInTheDocument()
    expect(screen.queryByRole('textbox', { name: /GitHub/ })).not.toBeInTheDocument()
  })

  it('saves display name, timezone, language, and interests from the visible fields', async () => {
    const fetchMock = installApi()
    const user = userEvent.setup()
    renderPage()

    const displayName = await screen.findByLabelText('نام نمایشی')
    const timezone = screen.getByLabelText('منطقه زمانی')
    const language = screen.getByLabelText('زبان')
    await user.clear(displayName)
    await user.type(displayName, '  نام تازه  ')
    await user.clear(timezone)
    await user.type(timezone, 'Europe/Berlin')
    await user.clear(language)
    await user.type(language, ' fa ')
    await user.type(screen.getByLabelText('علاقه‌مندی تازه'), 'PostgreSQL')
    await user.click(screen.getByRole('button', { name: 'ذخیره پروفایل' }))

    await screen.findByText('اطلاعات پروفایل ذخیره شد.')
    const patch = callsFor(fetchMock, '/api/v1/profile/', 'PATCH')
    expect(patch).toHaveLength(1)
    expect(bodyOf(patch[0])).toEqual({
      display_name: 'نام تازه',
      timezone: 'Europe/Berlin',
      language: 'fa',
      interests: ['Django', 'PostgreSQL'],
    })
    expect((patch[0][1] as RequestInit).credentials).toBe('include')
    expect(((patch[0][1] as RequestInit).headers as Headers).get('X-CSRFToken')).toBe('csrf-token')
    expect(displayName).toHaveValue('نام تازه')
    expect(language).toHaveValue('fa')
    expect(screen.getByText('PostgreSQL')).toBeInTheDocument()
    expect(callsFor(fetchMock, '/api/v1/profile/select-role/', 'POST')).toHaveLength(0)
  })

  it('keeps the edited timezone when the server rejects it', async () => {
    const fetchMock = installApi({
      patchFailure: {
        status: 400,
        data: { timezone: ['Enter a valid IANA timezone name.'] },
      },
    })
    const user = userEvent.setup()
    renderPage()

    const timezone = await screen.findByLabelText('منطقه زمانی')
    await user.clear(timezone)
    await user.type(timezone, 'Not/AZone')
    await user.click(screen.getByRole('button', { name: 'ذخیره پروفایل' }))

    expect(await screen.findByText('نام منطقه زمانی باید یک نام معتبر IANA باشد.')).toBeInTheDocument()
    expect(timezone).toHaveValue('Not/AZone')
    expect(screen.getByLabelText('نام نمایشی')).toHaveValue('نام نمایشی از API')
    expect(callsFor(fetchMock, '/api/v1/profile/', 'PATCH')).toHaveLength(1)
  })

  it('blocks a duplicate interest before sending the profile update', async () => {
    const fetchMock = installApi()
    const user = userEvent.setup()
    renderPage()

    await screen.findByLabelText('علاقه‌مندی تازه')
    await user.type(screen.getByLabelText('علاقه‌مندی تازه'), 'django')
    await user.click(screen.getByRole('button', { name: 'افزودن' }))

    expect(screen.getByText('این علاقه‌مندی قبلاً اضافه شده است.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'ذخیره پروفایل' }))
    expect(callsFor(fetchMock, '/api/v1/profile/', 'PATCH')).toHaveLength(0)
    expect(screen.getAllByText('Django')).toHaveLength(1)
  })

  it('creates, updates, and deletes a link through the link API', async () => {
    const fetchMock = installApi()
    const user = userEvent.setup()
    renderPage()

    await screen.findByRole('link', { name: 'https://example.com/existing' })
    await user.click(screen.getByRole('button', { name: 'ثبت لینک' }))
    expect(screen.getByText('نوع لینک لازم است.')).toBeInTheDocument()
    expect(callsFor(fetchMock, '/api/v1/profile/links/', 'POST')).toHaveLength(0)

    await user.selectOptions(screen.getByLabelText('نوع لینک'), 'PORTFOLIO')
    await user.type(screen.getByLabelText('نشانی لینک'), 'https://example.com/portfolio')
    await user.type(screen.getByLabelText('برچسب لینک'), 'نمونه‌کار من')
    await user.type(screen.getByLabelText('ترتیب لینک'), '32768')
    await user.click(screen.getByRole('button', { name: 'ثبت لینک' }))
    expect(screen.getByText('ترتیب باید عدد صحیح از ۰ تا ۳۲۷۶۷ باشد.')).toBeInTheDocument()

    await user.clear(screen.getByLabelText('ترتیب لینک'))
    await user.type(screen.getByLabelText('ترتیب لینک'), '2')
    await user.click(screen.getByRole('button', { name: 'ثبت لینک' }))

    expect(await screen.findByRole('link', { name: 'https://example.com/portfolio' })).toBeInTheDocument()
    expect(bodyOf(callsFor(fetchMock, '/api/v1/profile/links/', 'POST')[0])).toEqual({
      link_type: 'PORTFOLIO',
      url: 'https://example.com/portfolio',
      label: 'نمونه‌کار من',
      position: 2,
    })

    await user.click(screen.getByRole('button', { name: 'ویرایش https://example.com/portfolio' }))
    const label = screen.getByLabelText('برچسب لینک')
    expect(label).toHaveValue('نمونه‌کار من')
    await user.clear(label)
    await user.type(label, 'نسخه تازه')
    await user.click(screen.getByRole('button', { name: 'به‌روزرسانی لینک' }))

    expect(await screen.findByText('نسخه تازه')).toBeInTheDocument()
    const patch = callsFor(fetchMock, '/api/v1/profile/links/link-created/', 'PATCH')
    expect(bodyOf(patch[0])).toMatchObject({ label: 'نسخه تازه', url: 'https://example.com/portfolio' })

    await user.click(screen.getByRole('button', { name: 'حذف https://example.com/portfolio' }))
    await waitFor(() => {
      expect(screen.queryByRole('link', { name: 'https://example.com/portfolio' })).not.toBeInTheDocument()
    })
    expect(callsFor(fetchMock, '/api/v1/profile/links/link-created/', 'DELETE')).toHaveLength(1)
    expect(screen.getByRole('link', { name: 'https://example.com/existing' })).toBeInTheDocument()
  })

  it('shows the server duplicate-link error and keeps the typed URL', async () => {
    installApi({
      linkFailure: {
        status: 400,
        data: { url: ['This URL is already registered for the profile.'] },
      },
    })
    const user = userEvent.setup()
    renderPage()

    await screen.findByLabelText('نوع لینک')
    await user.selectOptions(screen.getByLabelText('نوع لینک'), 'PROJECT')
    await user.type(screen.getByLabelText('نشانی لینک'), 'https://example.com/existing')
    await user.click(screen.getByRole('button', { name: 'ثبت لینک' }))

    expect(await screen.findByText('این نشانی قبلاً برای پروفایل ثبت شده است.')).toBeInTheDocument()
    expect(screen.getByLabelText('نشانی لینک')).toHaveValue('https://example.com/existing')
  })

  it('keeps a saved link visible when refreshing the profile fails', async () => {
    installApi({ failRefresh: true })
    const user = userEvent.setup()
    renderPage()

    await screen.findByLabelText('نوع لینک')
    await user.selectOptions(screen.getByLabelText('نوع لینک'), 'PROFILE')
    await user.type(screen.getByLabelText('نشانی لینک'), 'https://example.com/kept')
    await user.click(screen.getByRole('button', { name: 'ثبت لینک' }))

    expect(await screen.findByText('لینک ذخیره شد، اما خواندن دوباره پروفایل ممکن نشد.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'https://example.com/kept' })).toBeInTheDocument()
  })

  it('adds and removes a skill, and hides a stack the profile already has', async () => {
    const fetchMock = installApi()
    const user = userEvent.setup()
    renderPage()

    const skillSelect = await screen.findByLabelText('مهارت')
    expect(within(skillSelect).queryByRole('option', { name: 'Django API' })).not.toBeInTheDocument()
    expect(within(skillSelect).getByRole('option', { name: 'React API' })).toBeInTheDocument()

    await user.selectOptions(skillSelect, 'stack-react')
    await user.click(screen.getByRole('button', { name: 'افزودن مهارت' }))

    expect(await screen.findByText('React API')).toBeInTheDocument()
    expect(bodyOf(callsFor(fetchMock, '/api/v1/profile/skills/', 'POST')[0])).toEqual({
      technology_stack_id: 'stack-react',
    })
    expect(screen.getByText('همه مهارت‌های فهرست برای این پروفایل ثبت شده‌اند.')).toBeInTheDocument()
    expect(screen.queryByLabelText('مهارت')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'حذف React API' }))
    await waitFor(() => {
      expect(screen.queryByRole('button', { name: 'حذف React API' })).not.toBeInTheDocument()
    })
    expect(callsFor(fetchMock, '/api/v1/profile/skills/skill-created/', 'DELETE')).toHaveLength(1)
    expect(within(screen.getByLabelText('مهارت')).getByRole('option', { name: 'React API' })).toBeInTheDocument()
  })

  it('shows a duplicate-skill response without clearing the selection', async () => {
    installApi({
      skillFailure: {
        status: 400,
        data: { technology_stack_id: ['This skill is already registered.'] },
      },
    })
    const user = userEvent.setup()
    renderPage()

    const skillSelect = await screen.findByLabelText('مهارت')
    await user.selectOptions(skillSelect, 'stack-react')
    await user.click(screen.getByRole('button', { name: 'افزودن مهارت' }))

    expect(await screen.findByText('این مهارت قبلاً ثبت شده است.')).toBeInTheDocument()
    expect(skillSelect).toHaveValue('stack-react')
  })

  it('reloads the stack catalog after it fails and still shows saved skills', async () => {
    installApi({ stacksFailure: { status: 500, data: { detail: 'unavailable' } } })
    const user = userEvent.setup()
    renderPage()

    expect(await screen.findByText('Django API')).toBeInTheDocument()
    expect(screen.getByText('فهرست مهارت‌ها از سرور دریافت نشد.')).toBeInTheDocument()
    expect(screen.queryByLabelText('مهارت')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'دریافت دوباره فهرست مهارت‌ها' }))

    expect(await screen.findByLabelText('مهارت')).toBeInTheDocument()
    expect(screen.queryByText('فهرست مهارت‌ها از سرور دریافت نشد.')).not.toBeInTheDocument()
  })

  it('retries a failed profile load and reports a missing session', async () => {
    const fetchMock = installApi({
      profileFailure: { status: 500, data: { detail: 'unavailable' } },
    })
    const user = userEvent.setup()
    renderPage()

    expect(await screen.findByText('دریافت پروفایل از سرور ممکن نشد. دوباره تلاش کنید.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'تلاش دوباره' }))
    expect(await screen.findByDisplayValue('نام نمایشی از API')).toBeInTheDocument()
    expect(callsFor(fetchMock, '/api/v1/profile/')).toHaveLength(2)

    vi.unstubAllGlobals()
    const refreshSession = vi.fn(async () => undefined)
    installApi({
      profileFailure: {
        status: 403,
        data: { detail: 'Authentication credentials were not provided.' },
      },
    })
    renderPage(refreshSession)

    expect(await screen.findByText('نشست شما پایان یافته است. برای ادامه دوباره وارد شوید.')).toBeInTheDocument()
    await waitFor(() => expect(refreshSession).toHaveBeenCalledTimes(1))
  })

  it('renders inside the profile shell from the sidebar route', async () => {
    installApi()
    const auth: AuthContextValue = {
      status: 'authenticated',
      user: { id: 'session-user', email: 'session-user@example.test' },
      error: null,
      refreshSession: vi.fn(async () => undefined),
      logout: vi.fn(async () => undefined),
      authenticate: vi.fn(async () => undefined),
    }
    const router = createMemoryRouter(appRoutes, { initialEntries: ['/profile/setup'] })
    render(
      <AuthContext.Provider value={auth}>
        <RouterProvider router={router} />
      </AuthContext.Provider>,
    )

    expect(await screen.findByRole('heading', { name: 'تنظیمات پروفایل' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'گسترش سایدبار' })).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'بخش‌های پروفایل' })
    expect(within(nav).getByRole('link', { name: 'تنظیمات پروفایل' })).toHaveAttribute('aria-current', 'page')
    expect(router.state.location.pathname).toBe('/profile/setup')
  })
})
