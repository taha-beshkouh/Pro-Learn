import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { SprintStepper } from '../components/profile/SprintStepper'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { EmptyState } from '../components/ui/EmptyState'
import { LoadingState } from '../components/ui/LoadingState'
import {
  DashboardContractError,
  loadDashboardPageData,
  type DashboardPageData,
} from '../lib/api/dashboard'
import { isMissingSession } from '../lib/api/auth'
import { ApiError } from '../lib/api/client'
import { buildDashboardViewModel } from '../lib/dashboardView'
import '../styles/profile.css'

type LoadState =
  | { status: 'loading' }
  | { status: 'empty' }
  | { status: 'error'; error: unknown }
  | { status: 'success'; data: DashboardPageData }

const dateFormatter = new Intl.DateTimeFormat('fa-IR', {
  dateStyle: 'medium',
  timeStyle: 'short',
})
const numberFormatter = new Intl.NumberFormat('fa-IR')

function projectErrorMessage(error: unknown) {
  if (error instanceof DashboardContractError) {
    return 'اطلاعات ProjectRun با نسخه یا اسپرینت‌های آن هماهنگ نیست. صفحه را دوباره بارگذاری کنید.'
  }
  if (error instanceof ApiError) {
    if (isMissingSession(error)) {
      return 'نشست شما پایان یافته است. برای ادامه دوباره وارد شوید.'
    }
    if (error.status === 403) {
      return 'اجازه دسترسی به این ProjectRun برای حساب شما وجود ندارد.'
    }
    return 'دریافت اطلاعات پروژه فعال ممکن نشد. کمی بعد دوباره تلاش کنید.'
  }
  return 'ارتباط با سرور برقرار نشد. اتصال اینترنت را بررسی و دوباره تلاش کنید.'
}

export function CurrentProjectPage() {
  const auth = useAuth()
  const [loadState, setLoadState] = useState<LoadState>({ status: 'loading' })
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    void loadDashboardPageData(controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return
        setLoadState(data ? { status: 'success', data } : { status: 'empty' })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setLoadState({ status: 'error', error })
        if (isMissingSession(error)) {
          void auth.refreshSession()
        }
      })

    return () => controller.abort()
  }, [auth, reloadKey])

  function retry() {
    setLoadState({ status: 'loading' })
    setReloadKey((current) => current + 1)
  }

  if (loadState.status === 'loading') {
    return (
      <div className="profile-state" dir="rtl" aria-busy="true">
        <LoadingState message="در حال دریافت ProjectRun از سرور..." />
      </div>
    )
  }

  if (loadState.status === 'empty') {
    return (
      <div className="profile-state" dir="rtl">
        <EmptyState
          title="ProjectRun فعالی ندارید"
          description="در حال حاضر پروژه فعالی برای این حساب در پاسخ سرور وجود ندارد. اگر Ready Check شما به‌تازگی تکمیل شده، وضعیت را دوباره بررسی کنید."
        />
        <div className="profile-state-actions">
          <Button onClick={retry}>بررسی دوباره</Button>
          <Link to="/profile/ready-check">مشاهده Ready Check</Link>
          <Link to="/projects">مشاهده پروژه‌ها</Link>
        </div>
      </div>
    )
  }

  if (loadState.status === 'error') {
    return (
      <div className="profile-state" dir="rtl">
        <Alert tone="error">
          <h1>دریافت پروژه فعلی ممکن نشد</h1>
          <p>{projectErrorMessage(loadState.error)}</p>
        </Alert>
        <Button variant="secondary" onClick={retry}>
          تلاش دوباره
        </Button>
      </div>
    )
  }

  return <CurrentProjectSummary data={loadState.data} />
}

function CurrentProjectSummary({ data }: { data: DashboardPageData }) {
  const view = useMemo(() => buildDashboardViewModel(data), [data])
  const duration =
    view.project.durationWeeks === null
      ? 'در API ثبت نشده'
      : `${numberFormatter.format(view.project.durationWeeks)} هفته`
  const deadlineStamp = Date.parse(view.projectRun.deadlineAt)
  const summary = view.project.summary.trim()
  const caption = view.currentSprint
    ? `وضعیت الان ${view.currentSprint.title} است. ${view.nextAction.description}`
    : view.nextAction.description

  return (
    <div className="profile-page" dir="rtl">
      <header className="profile-hero">
        <h1 dir="auto">{view.project.name}</h1>
        <span className="profile-level" dir="auto">
          {view.project.levelName}
        </span>
        <p className="profile-duration">
          <strong>{duration}</strong>
          <span>زمان کل پروژه</span>
        </p>
      </header>

      <div className="profile-summary-row">
        <section className="profile-summary" aria-labelledby="project-summary-title">
          <h2 id="project-summary-title">خلاصه این پروژه</h2>
          <p dir="auto">
            {summary || 'خلاصه‌ای برای این پروژه در پاسخ سرور ثبت نشده است.'}
          </p>
          <p className="profile-role" dir="auto">
            نقش شما در این پروژه: {view.membership.role.name}
          </p>
        </section>
        <section className="profile-deadline" aria-labelledby="project-deadline-title">
          <p id="project-deadline-title">مهلت پروژه</p>
          <time dateTime={view.projectRun.deadlineAt} dir="ltr">
            {Number.isNaN(deadlineStamp)
              ? 'زمان نامعتبر'
              : dateFormatter.format(deadlineStamp)}
          </time>
        </section>
      </div>

      <section aria-label="مسیر اسپرینت">
        <SprintStepper sprints={view.sprints} />
        <p className="profile-sprint-caption">{caption}</p>
      </section>

      <div className="profile-actions">
        <Link className="profile-workspace-link" to="/profile/workspace">
          work space
        </Link>
      </div>
    </div>
  )
}
