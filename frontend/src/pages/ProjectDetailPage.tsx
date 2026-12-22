import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import backendIllustration from '../assets/home/peep-bangs.svg'
import designerIllustration from '../assets/home/peep-shrug.svg'
import frontendIllustration from '../assets/home/peep-sunglasses.svg'
import teamIcon from '../assets/project-detail/user.png'
import { HomeFooter } from '../components/home/HomeFooter'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { EmptyState } from '../components/ui/EmptyState'
import { LoadingState } from '../components/ui/LoadingState'
import { ApiError } from '../lib/api/client'
import { loadProjectVersionDetail } from '../lib/api/projectDetail'
import type {
  ProjectRoleRequirement,
  ProjectVersionDetailResponse,
  ProjectWorkItem,
  SprintTemplate,
  TechnologyStack,
} from '../lib/api/types'
import '../styles/project-detail.css'

type LoadState =
  | { status: 'loading'; project: null; error: null }
  | { status: 'success'; project: ProjectVersionDetailResponse; error: null }
  | { status: 'error'; project: null; error: Error }

type WorkItemGroup = {
  id: string
  label: string
  items: ProjectWorkItem[]
}

const initialLoadState: LoadState = {
  status: 'loading',
  project: null,
  error: null,
}

const descriptionCollapseThreshold = 420

// Illustration choices follow the homepage role cards; labels come from the API.
const roleIllustrations: Record<string, string> = {
  BACKEND_DEVELOPER: backendIllustration,
  FRONTEND_DEVELOPER: frontendIllustration,
  PRODUCT_DESIGNER: designerIllustration,
}

function asError(error: unknown) {
  return error instanceof Error
    ? error
    : new Error('دریافت جزئیات پروژه ممکن نشد.')
}

function formatWeeklyEffort(
  minimum: number | null,
  maximum: number | null,
) {
  if (minimum === null && maximum === null) {
    return null
  }
  if (minimum !== null && maximum !== null) {
    return minimum === maximum
      ? `${minimum} ساعت در هفته`
      : `${minimum} تا ${maximum} ساعت در هفته`
  }
  return minimum !== null
    ? `از ${minimum} ساعت در هفته`
    : `تا ${maximum} ساعت در هفته`
}

function policyPresentation(policy: ProjectRoleRequirement['stack_policy']) {
  switch (policy) {
    case 'FIXED':
      return {
        label: 'FIXED · ثابت',
        description: 'استک این نقش از قبل برای پروژه مشخص شده است.',
      }
    case 'ALLOWLIST':
      return {
        label: 'ALLOWLIST · فهرست مجاز',
        description: 'استک این نقش از میان گزینه‌های پیکربندی‌شده انتخاب می‌شود.',
      }
    case 'OPEN':
      return {
        label: 'OPEN · انتخاب باز',
        description: 'گزینه‌های این نقش از استک‌های سازگار ثبت‌شده کاربر تعیین می‌شوند.',
      }
    default:
      return {
        label: 'بدون استک فنی',
        description: 'این نقش برای حضور در پروژه به انتخاب استک فنی نیاز ندارد.',
      }
  }
}

function sprintWorkGroups(
  project: ProjectVersionDetailResponse,
  sprint: SprintTemplate,
) {
  const groups: WorkItemGroup[] = []
  const sharedItems = project.shared_work_items.filter(
    (item) => item.sprint_template?.id === sprint.id,
  )

  if (sharedItems.length > 0) {
    groups.push({ id: 'shared', label: 'کارهای مشترک تیم', items: sharedItems })
  }

  if (project.role_context) {
    const roleItems = project.role_context.work_items.filter(
      (item) => item.sprint_template?.id === sprint.id,
    )
    if (roleItems.length > 0) {
      groups.push({
        id: project.role_context.role.id,
        label: `کارهای نقش ${project.role_context.role.name}`,
        items: roleItems,
      })
    }
    return groups
  }

  const roleGroups = new Map<string, WorkItemGroup>()
  for (const item of project.work_items) {
    if (!item.role || item.sprint_template?.id !== sprint.id) {
      continue
    }
    const stackKey = item.technology_stack?.id ?? 'any-stack'
    const groupId = `${item.role.id}:${stackKey}`
    const existingGroup = roleGroups.get(groupId)
    if (existingGroup) {
      existingGroup.items.push(item)
      continue
    }
    roleGroups.set(groupId, {
      id: groupId,
      label: item.technology_stack
        ? `${item.role.name} · ${item.technology_stack.name}`
        : item.role.name,
      items: [item],
    })
  }

  groups.push(...roleGroups.values())
  return groups
}

function StackList({ stacks }: { stacks: TechnologyStack[] }) {
  if (stacks.length === 0) {
    return null
  }

  return (
    <ul className="project-detail__stack-list" aria-label="استک‌های ثبت‌شده">
      {stacks.map((stack) => (
        <li key={stack.id} dir="ltr" title={stack.code}>
          {stack.name}
        </li>
      ))}
    </ul>
  )
}

function SprintAccordion({ project }: { project: ProjectVersionDetailResponse }) {
  const [showAll, setShowAll] = useState(false)
  const [expandedSprintIds, setExpandedSprintIds] = useState<Set<string>>(
    () => new Set(),
  )

  function toggleSprint(sprintId: string) {
    setExpandedSprintIds((current) => {
      const next = new Set(current)
      if (next.has(sprintId)) {
        next.delete(sprintId)
      } else {
        next.add(sprintId)
      }
      return next
    })
  }

  if (project.sprint_templates.length === 0) {
    return (
      <EmptyState
        title="Sprint ثبت نشده است"
        description="برای این نسخه هنوز Sprint منتشرشده‌ای در دسترس نیست."
      />
    )
  }

  const visibleSprints = showAll
    ? project.sprint_templates
    : project.sprint_templates.slice(0, 3)

  return (
    <>
      <div className="project-detail__sprint-list" id="project-sprint-list">
        {visibleSprints.map((sprint) => {
          const expanded = expandedSprintIds.has(sprint.id)
          const panelId = `sprint-panel-${sprint.id}`
          const triggerId = `sprint-trigger-${sprint.id}`
          const groups = sprintWorkGroups(project, sprint)
          const preview = !showAll && project.sprint_templates.length > 3 &&
            sprint === visibleSprints.at(-1) && !expanded

          return (
            <article
              className={`project-detail__sprint${preview ? ' is-preview' : ''}`}
              key={sprint.id}
            >
              <h3>
                <button
                  className="project-detail__sprint-trigger"
                  id={triggerId}
                  type="button"
                  aria-controls={panelId}
                  aria-expanded={expanded}
                  onClick={() => toggleSprint(sprint.id)}
                >
                  <span dir="ltr">Sprint {sprint.sequence}</span>
                  <span className="sr-only" dir="auto">{sprint.title}</span>
                  <span className="project-detail__sprint-caret" aria-hidden="true">
                    {expanded ? '−' : '+'}
                  </span>
                </button>
              </h3>

              <Card className="project-detail__sprint-summary">
                <h4 dir="auto">{sprint.title}</h4>
                {sprint.brief.trim() ? <p dir="auto">{sprint.brief}</p> : null}
                <div
                  className="project-detail__sprint-panel"
                  id={panelId}
                  role="region"
                  aria-labelledby={triggerId}
                  hidden={!expanded}
                >
                  {groups.length > 0 ? (
                    groups.map((group) => (
                      <section className="project-detail__work-group" key={group.id}>
                        <h5 dir="auto">{group.label}</h5>
                        <ol>
                          {group.items.map((item) => (
                            <li key={item.id}>
                              <strong dir="auto">{item.title}</strong>
                              {item.description.trim() ? (
                                <p dir="auto">{item.description}</p>
                              ) : null}
                            </li>
                          ))}
                        </ol>
                      </section>
                    ))
                  ) : (
                    <p className="project-detail__inline-empty">
                      برای این Sprint محتوای کاری مرتبطی ثبت نشده است.
                    </p>
                  )}
                </div>
              </Card>
            </article>
          )
        })}
      </div>
      {project.sprint_templates.length > 3 ? (
        <button
          className="project-detail__text-toggle"
          type="button"
          aria-controls="project-sprint-list"
          aria-expanded={showAll}
          onClick={() => setShowAll((current) => !current)}
        >
          {showAll ? 'مشاهده کمتر' : 'مشاهده بیشتر'}
        </button>
      ) : null}
    </>
  )
}

function SectionHeading({
  id,
  title,
}: {
  id: string
  title: string
}) {
  return (
    <header className="project-detail__section-heading">
      <h2 id={id}>{title}</h2>
    </header>
  )
}

export function ProjectDetailPage() {
  const { projectVersionId } = useParams()
  const [loadState, setLoadState] = useState<LoadState>(initialLoadState)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    if (!projectVersionId) {
      return
    }

    const controller = new AbortController()
    let active = true

    void loadProjectVersionDetail(projectVersionId, controller.signal)
      .then((project) => {
        if (active) {
          setLoadState({ status: 'success', project, error: null })
        }
      })
      .catch((error: unknown) => {
        if (active && !controller.signal.aborted) {
          setLoadState({ status: 'error', project: null, error: asError(error) })
        }
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [projectVersionId, reloadKey])

  function retry() {
    setLoadState(initialLoadState)
    setReloadKey((current) => current + 1)
  }

  if (loadState.status === 'loading') {
    return (
      <div className="project-detail-page" dir="rtl">
        <div className="project-detail__state" aria-busy="true">
          <LoadingState message="در حال دریافت جزئیات نسخه پروژه..." />
        </div>
        <HomeFooter />
      </div>
    )
  }

  if (loadState.status === 'error') {
    const notFound =
      loadState.error instanceof ApiError && loadState.error.status === 404

    return (
      <div className="project-detail-page" dir="rtl">
        <div className="project-detail__state">
          {notFound ? (
            <EmptyState
              title="این نسخه پروژه در دسترس نیست"
              description="نسخه درخواستی پیدا نشد یا هنوز منتشر نشده است."
            />
          ) : (
            <Alert className="project-detail__error" tone="error">
              <h1>دریافت جزئیات پروژه ممکن نشد</h1>
              <p>{loadState.error.message}</p>
              <Button variant="secondary" onClick={retry}>
                تلاش دوباره
              </Button>
            </Alert>
          )}
          <Link className="project-detail__back-link" to="/projects">
            بازگشت به پروژه‌ها
          </Link>
        </div>
        <HomeFooter />
      </div>
    )
  }

  return <ProjectDetailContent key={loadState.project.id} project={loadState.project} />
}

function ProjectDetailContent({ project }: { project: ProjectVersionDetailResponse }) {
  const [descriptionExpanded, setDescriptionExpanded] = useState(false)
  const selectedRole = project.role_context?.role
  const illustration = selectedRole ? roleIllustrations[selectedRole.code] : undefined
  const fullDescription = project.full_description.trim()
  const descriptionIsLong =
    fullDescription.length > descriptionCollapseThreshold
  const weeklyEffort = formatWeeklyEffort(
    project.weekly_effort_hours_min,
    project.weekly_effort_hours_max,
  )
  const meta = [
    {
      label: 'سطح پروژه',
      value: `${project.project_template.level.name} · ${project.project_template.level.number}`,
      ltr: true,
    },
    project.duration_weeks !== null
      ? { label: 'مدت پروژه', value: `${project.duration_weeks} هفته` }
      : null,
    project.sprint_count !== null
      ? { label: 'تعداد Sprint', value: `${project.sprint_count} Sprint`, ltr: true }
      : null,
    weeklyEffort ? { label: 'زمان هفتگی', value: weeklyEffort } : null,
  ].filter((item): item is { label: string; value: string; ltr?: boolean } => Boolean(item))

  const prerequisiteGroups = project.role_context
    ? [
        {
          role: project.role_context.role,
          prerequisites: project.role_context.prerequisites,
        },
      ]
    : project.role_requirements
        .filter((requirement) => requirement.prerequisites.length > 0)
        .map((requirement) => ({
          role: requirement.role,
          prerequisites: requirement.prerequisites,
        }))

  return (
    <div className="project-detail-page" dir="rtl">
      <div className="project-detail__content">
        <header className="project-detail__hero">
          <div className="project-detail__hero-copy">
            <h1 dir="auto">{project.project_template.name}</h1>
            {project.summary.trim() ? (
              <p className="project-detail__summary" dir="auto">
                {project.summary}
              </p>
            ) : (
              <p className="project-detail__summary project-detail__summary--empty">
                خلاصه‌ای برای این نسخه ثبت نشده است.
              </p>
            )}
            <section
              className="project-detail__overview"
              aria-labelledby="project-overview-title"
            >
              <h2 id="project-overview-title">توضیحات کلی</h2>
              <dl className="project-detail__meta">
                {meta.map((item) => (
                  <div key={item.label}>
                    <dt>{item.label}</dt>
                    <dd dir={item.ltr ? 'ltr' : 'auto'}>{item.value}</dd>
                  </div>
                ))}
              </dl>
              {project.role_context?.context.trim() ? (
                <p className="project-detail__role-context" dir="auto">
                  {project.role_context.context}
                </p>
              ) : null}
              <details className="project-detail__prerequisites">
                <summary>پیش‌نیازهای نقش</summary>
                {prerequisiteGroups.some((group) => group.prerequisites.length > 0) ? (
                  <div className="project-detail__prerequisite-grid">
                    {prerequisiteGroups
                      .filter((group) => group.prerequisites.length > 0)
                      .map((group) => (
                        <div className="project-detail__prerequisite-card" key={group.role.id}>
                          <h3 dir="auto">{group.role.name}</h3>
                          <ol>
                            {group.prerequisites.map((prerequisite) => (
                              <li key={prerequisite.id}>
                                <strong dir="auto">{prerequisite.title}</strong>
                                {prerequisite.description.trim() ? (
                                  <p dir="auto">{prerequisite.description}</p>
                                ) : null}
                              </li>
                            ))}
                          </ol>
                        </div>
                      ))}
                  </div>
                ) : (
                  <EmptyState
                    title="پیش‌نیازی ثبت نشده است"
                    description="برای نقش‌های این نسخه پیش‌نیازی در API ثبت نشده است."
                  />
                )}
              </details>
            </section>
          </div>
          <aside className="project-detail__your-role" aria-labelledby="project-your-role-title">
            <h2 id="project-your-role-title">نقش شما</h2>
            {selectedRole ? (
              <>
                {illustration ? (
                  <div className="project-detail__role-art" aria-hidden="true">
                    <img src={illustration} width="200" height="270" alt="" />
                  </div>
                ) : null}
                <p className="project-detail__role-label" dir="auto">{selectedRole.name}</p>
              </>
            ) : (
              <p className="project-detail__role-unselected">هنوز نقشی انتخاب نشده است.</p>
            )}
          </aside>
        </header>

        <nav className="project-detail__section-nav" aria-label="بخش‌های اطلاعات پروژه">
          <a href="#project-description">توضیح پروژه</a>
          <a href="#project-sprints">سر فصل ها</a>
          <a href="#project-stacks">ابزار ها</a>
          <a href="#project-roles">اعضای تیم</a>
        </nav>

        <div>
          <section
            className="project-detail__section project-detail__description"
            id="project-description"
            aria-labelledby="project-description-title"
          >
            <SectionHeading
              id="project-description-title"
              title="توضیح پروژه"
            />
            {fullDescription ? (
              <div className="project-detail__description-card">
                <div
                  className={
                    descriptionIsLong && !descriptionExpanded
                      ? 'project-detail__description-copy is-collapsed'
                      : 'project-detail__description-copy'
                  }
                  id="project-full-description"
                >
                  <p dir="auto">{fullDescription}</p>
                </div>
                {descriptionIsLong ? (
                  <button
                    className="project-detail__text-toggle"
                    type="button"
                    aria-controls="project-full-description"
                    aria-expanded={descriptionExpanded}
                    onClick={() => setDescriptionExpanded((current) => !current)}
                  >
                    {descriptionExpanded ? 'مشاهده کمتر' : 'مشاهده بیشتر'}
                  </button>
                ) : null}
              </div>
            ) : (
              <EmptyState
                title="توضیح کامل ثبت نشده است"
                description="برای این نسخه محتوای تکمیلی در دسترس نیست."
              />
            )}
          </section>

          <section
            className="project-detail__section project-detail__sprints"
            id="project-sprints"
            aria-labelledby="project-sprints-title"
          >
            <SectionHeading
              id="project-sprints-title"
              title="سر فصل ها"
            />
            <SprintAccordion project={project} />
          </section>

          <section
            className="project-detail__section project-detail__tools"
            id="project-stacks"
            aria-labelledby="project-stacks-title"
          >
            <SectionHeading
              id="project-stacks-title"
              title="ابزار ها"
            />
            {project.role_requirements.length > 0 ? (
              <div className="project-detail__tools-frame">
                <div className="project-detail__stack-grid">
                  {project.role_requirements.map((requirement) => {
                    const policy = policyPresentation(requirement.stack_policy)
                    const roleContext =
                      project.role_context?.role.id === requirement.role.id
                        ? project.role_context
                        : null
                    const availableStacks =
                      requirement.stack_policy === 'OPEN' && roleContext
                        ? roleContext.compatible_stacks
                        : requirement.configured_stacks

                    return (
                      <div className="project-detail__stack-card" key={requirement.id}>
                        <div className="project-detail__stack-card-heading">
                          <h3 dir="ltr">{requirement.role.name}</h3>
                          <span className="project-detail__policy" dir="auto">
                            {policy.label}
                          </span>
                        </div>
                        <p>{policy.description}</p>
                        <StackList stacks={availableStacks} />
                        {roleContext?.selected_stack ? (
                          <p className="project-detail__selected-stack">
                            انتخاب فعلی:
                            <b dir="ltr">{roleContext.selected_stack.name}</b>
                          </p>
                        ) : null}
                        {requirement.requires_stack && availableStacks.length === 0 ? (
                          <p className="project-detail__inline-empty">
                            استک قابل نمایش برای این نقش از API دریافت نشد.
                          </p>
                        ) : null}
                      </div>
                    )
                  })}
                </div>
                {project.participant_database.trim() ? (
                  <p className="project-detail__database">
                    پایگاه دادهٔ پروژه: <bdi>{project.participant_database}</bdi>
                  </p>
                ) : null}
              </div>
            ) : (
              <EmptyState
                title="سیاست استک ثبت نشده است"
                description="برای این نسخه نقش یا تنظیمات استکی در دسترس نیست."
              />
            )}
          </section>

          <section
            className="project-detail__participation"
            id="project-roles"
            aria-labelledby="project-roles-title"
          >
            <div className="project-detail__team">
              <h2 id="project-roles-title">نقش‌های موردنیاز تیم</h2>
              {project.role_requirements.length > 0 ? (
                <Card className="project-detail__team-card">
                  <h3>
                    <img src={teamIcon} width="30" height="30" alt="" />
                    اعضای تیم
                  </h3>
                  <ul className="project-detail__role-list">
                    {project.role_requirements.map((requirement) => {
                      const selected =
                        project.role_context?.role.id === requirement.role.id
                      return (
                        <li key={requirement.id} title={requirement.context || undefined}>
                          <span dir="auto">{requirement.role.name}</span>
                          {selected ? (
                            <span className="project-detail__role-selected">نقش شما</span>
                          ) : null}
                        </li>
                      )
                    })}
                  </ul>
                </Card>
              ) : (
                <EmptyState
                  title="نقشی ثبت نشده است"
                  description="برای این نسخه نقش موردنیازی در دسترس نیست."
                />
              )}
            </div>
            <div className="project-detail__final-cta">
              <p>
                {selectedRole
                  ? <>شرکت در پروژه به عنوان <bdi>{selectedRole.name}</bdi></>
                  : 'برای ادامه، نقش و استک همین پروژه را انتخاب کن.'}
              </p>
              <Link
                className="home-button home-button--primary"
                to={`/projects/${encodeURIComponent(project.id)}/stack-selection`}
              >
                <span className="home-button__label">شرکت در پروژه</span>
              </Link>
            </div>
          </section>
        </div>
      </div>
      <HomeFooter />
    </div>
  )
}
