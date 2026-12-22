import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { LoadingState } from '../components/ui/LoadingState'
import { isMissingSession } from '../lib/api/auth'
import { ApiError } from '../lib/api/client'
import {
  addProfileSkill,
  createProfileLink,
  deleteProfileLink,
  deleteProfileSkill,
  loadCurrentProfile,
  loadTechnologyStacks,
  profileErrorMessages,
  profileFieldMessages,
  updateCurrentProfile,
  updateProfileLink,
} from '../lib/api/profile'
import type {
  ProfileLinkResponse,
  ProfileLinkType,
  ProfileLinkWriteRequest,
  ProfileUpdateRequest,
  TechnologyStack,
  UserProfileResponse,
  UserSkillResponse,
} from '../lib/api/types'
import '../styles/profile-setup.css'

// Same limits as ProfileUpdateSerializer and validate_interests.
const MAX_INTERESTS = 50
const MAX_INTEREST_LENGTH = 100
const MAX_LINK_POSITION = 32767

const PROFILE_FIELDS = ['display_name', 'timezone', 'language', 'interests'] as const
const LINK_FIELDS = ['link_type', 'url', 'label', 'position'] as const

const linkTypeLabels: Record<ProfileLinkType, string> = {
  PROFILE: 'پروفایل',
  PROJECT: 'پروژه',
  PORTFOLIO: 'نمونه‌کار',
  CASE_STUDY: 'مطالعه موردی',
}

const knownApiMessages: Record<string, string> = {
  'Interests must not be empty.': 'علاقه‌مندی نباید خالی باشد.',
  'Interests must be unique.': 'علاقه‌مندی‌ها نباید تکراری باشند.',
  'Enter a valid IANA timezone name.': 'نام منطقه زمانی باید یک نام معتبر IANA باشد.',
  'This URL is already registered for the profile.':
    'این نشانی قبلاً برای پروفایل ثبت شده است.',
  'This skill is already registered.': 'این مهارت قبلاً ثبت شده است.',
  'Enter a valid URL.': 'نشانی واردشده معتبر نیست.',
  'Profile not found.': 'اطلاعات پروفایل پیدا نشد.',
  'Profile link not found.': 'این لینک پیدا نشد.',
  'User skill not found.': 'این مهارت پیدا نشد.',
}

type Pending = 'profile' | 'link' | 'skill' | 'stacks'
type LinkDraft = {
  id: string | null
  link_type: ProfileLinkType | ''
  url: string
  label: string
  position: string
}

const emptyDraft: ProfileUpdateRequest = {
  display_name: '',
  timezone: '',
  language: '',
  interests: [],
}

const emptyLink: LinkDraft = {
  id: null,
  link_type: '',
  url: '',
  label: '',
  position: '',
}

function draftFrom(profile: UserProfileResponse): ProfileUpdateRequest {
  return {
    display_name: profile.display_name,
    timezone: profile.timezone,
    language: profile.language,
    interests: profile.interests,
  }
}

function isAbort(error: unknown) {
  return error instanceof Error && error.name === 'AbortError'
}

function translateApiMessage(message: string) {
  return knownApiMessages[message] ?? message
}

function loadErrorText(error: unknown) {
  if (!(error instanceof ApiError)) {
    return 'ارتباط با سرور برقرار نشد. اتصال اینترنت را بررسی و دوباره تلاش کنید.'
  }
  if (isMissingSession(error)) {
    return 'نشست شما پایان یافته است. برای ادامه دوباره وارد شوید.'
  }
  if (error.status === 404) return 'اطلاعات پروفایل پیدا نشد.'
  if (error.status === 403) return 'اجازه مشاهده پروفایل برای این حساب وجود ندارد.'
  return 'دریافت پروفایل از سرور ممکن نشد. دوباره تلاش کنید.'
}

function fieldText(error: unknown, field: string) {
  return profileFieldMessages(error, field).map(translateApiMessage).join(' ')
}

function mutationBanner(error: unknown, fields: readonly string[]) {
  if (!(error instanceof ApiError)) return profileErrorMessages(error)
  if (isMissingSession(error)) return profileErrorMessages(error)
  const payload = JSON.stringify(error.data ?? '')
  if (error.status === 403 && /csrf|<!DOCTYPE|<html/i.test(payload)) {
    return ['اعتبار امنیتی درخواست تأیید نشد. دوباره تلاش کنید.']
  }
  const owned = new Set(fields.flatMap((field) => profileFieldMessages(error, field)))
  return profileErrorMessages(error)
    .filter((message) => !owned.has(message))
    .map(translateApiMessage)
}

function sameInterest(left: string, right: string) {
  return left.localeCompare(right, undefined, { sensitivity: 'accent' }) === 0
}

function withInterest(
  interests: string[],
  value: string,
): { interests: string[] } | { error: string } {
  const interest = value.trim()
  if (!interest) return { error: 'علاقه‌مندی نباید خالی باشد.' }
  if (interest.length > MAX_INTEREST_LENGTH) {
    return { error: 'هر علاقه‌مندی حداکثر ۱۰۰ نویسه است.' }
  }
  if (interests.some((item) => sameInterest(item, interest))) {
    return { error: 'این علاقه‌مندی قبلاً اضافه شده است.' }
  }
  if (interests.length >= MAX_INTERESTS) {
    return { error: 'حداکثر ۵۰ علاقه‌مندی مجاز است.' }
  }
  return { interests: [...interests, interest] }
}

function linkWrite(
  draft: LinkDraft,
): { body: ProfileLinkWriteRequest } | { error: string; field: 'link_type' | 'url' | 'position' } {
  if (!draft.link_type) return { error: 'نوع لینک لازم است.', field: 'link_type' }
  const url = draft.url.trim()
  if (!url) return { error: 'نشانی لینک لازم است.', field: 'url' }
  const positionText = draft.position.trim()
  let position = 0
  if (positionText) {
    if (!/^\d+$/.test(positionText) || Number(positionText) > MAX_LINK_POSITION) {
      return { error: 'ترتیب باید عدد صحیح از ۰ تا ۳۲۷۶۷ باشد.', field: 'position' }
    }
    position = Number(positionText)
  }
  return {
    body: {
      link_type: draft.link_type,
      url,
      label: draft.label.trim(),
      position,
    },
  }
}

function linkTypeLabel(value: string) {
  return value in linkTypeLabels ? linkTypeLabels[value as ProfileLinkType] : value
}

function mergeLink(profile: UserProfileResponse, link: ProfileLinkResponse) {
  const exists = profile.links.some((item) => item.id === link.id)
  return {
    ...profile,
    links: exists
      ? profile.links.map((item) => (item.id === link.id ? link : item))
      : [...profile.links, link],
  }
}

function mergeSkill(profile: UserProfileResponse, skill: UserSkillResponse) {
  const exists = profile.skills.some((item) => item.id === skill.id)
  return {
    ...profile,
    skills: exists
      ? profile.skills.map((item) => (item.id === skill.id ? skill : item))
      : [...profile.skills, skill],
  }
}

export function ProfileSetupPage() {
  const auth = useAuth()
  const { refreshSession } = auth
  const lock = useRef(false)
  const [loadAttempt, setLoadAttempt] = useState(0)
  const [status, setStatus] = useState<'loading' | 'error' | 'ready'>('loading')
  const [loadError, setLoadError] = useState<unknown>(null)
  const [profile, setProfile] = useState<UserProfileResponse | null>(null)
  const [draft, setDraft] = useState<ProfileUpdateRequest>(emptyDraft)
  const [interestInput, setInterestInput] = useState('')
  const [interestError, setInterestError] = useState('')
  const [stacks, setStacks] = useState<TechnologyStack[]>([])
  const [stacksError, setStacksError] = useState<unknown>(null)
  const [selectedStackId, setSelectedStackId] = useState('')
  const [linkDraft, setLinkDraft] = useState<LinkDraft>(emptyLink)
  const [pending, setPending] = useState<Pending | null>(null)
  const [profileMessage, setProfileMessage] = useState<{
    tone: 'error' | 'success'
    text: string
  } | null>(null)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [linkMessage, setLinkMessage] = useState<{
    tone: 'error' | 'info'
    text: string
  } | null>(null)
  const [linkFieldErrors, setLinkFieldErrors] = useState<Record<string, string>>({})
  const [skillMessage, setSkillMessage] = useState<{
    tone: 'error' | 'info'
    text: string
  } | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false

    void (async () => {
      const [profileResult, stacksResult] = await Promise.allSettled([
        loadCurrentProfile(controller.signal),
        loadTechnologyStacks(controller.signal),
      ])
      if (cancelled || controller.signal.aborted) return
      if (profileResult.status === 'rejected') {
        if (!isAbort(profileResult.reason) && isMissingSession(profileResult.reason)) {
          void refreshSession()
        }
        setLoadError(profileResult.reason)
        setStatus('error')
        return
      }
      setProfile(profileResult.value)
      setDraft(draftFrom(profileResult.value))
      setInterestInput('')
      if (stacksResult.status === 'fulfilled') {
        setStacks(stacksResult.value)
        setStacksError(null)
      } else if (!isAbort(stacksResult.reason)) {
        setStacks([])
        setStacksError(stacksResult.reason)
      }
      setStatus('ready')
    })()

    return () => {
      cancelled = true
      controller.abort()
    }
  }, [loadAttempt, refreshSession])

  function updateDraft(patch: Partial<ProfileUpdateRequest>) {
    setProfileMessage(null)
    setFieldErrors({})
    setDraft((current) => ({ ...current, ...patch }))
  }

  function addInterest() {
    const result = withInterest(draft.interests, interestInput)
    if ('error' in result) {
      setInterestError(result.error)
      return
    }
    updateDraft({ interests: result.interests })
    setInterestInput('')
    setInterestError('')
  }

  async function reloadStacks() {
    if (lock.current) return
    lock.current = true
    setPending('stacks')
    try {
      setStacks(await loadTechnologyStacks())
      setStacksError(null)
    } catch (error) {
      if (isMissingSession(error)) void refreshSession()
      setStacksError(error)
    } finally {
      lock.current = false
      setPending(null)
    }
  }

  async function syncProfile(fallback: UserProfileResponse) {
    setProfile(fallback)
    try {
      setProfile(await loadCurrentProfile())
      return true
    } catch (error) {
      if (isMissingSession(error)) void refreshSession()
      return false
    }
  }

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (lock.current) return
    let interests = draft.interests
    if (interestInput.trim()) {
      const added = withInterest(interests, interestInput)
      if ('error' in added) {
        setInterestError(added.error)
        return
      }
      interests = added.interests
    }
    const changes = { ...draft, interests }
    lock.current = true
    setPending('profile')
    setProfileMessage(null)
    setFieldErrors({})
    setInterestError('')
    setDraft(changes)
    setInterestInput('')
    try {
      const saved = await updateCurrentProfile(changes)
      setProfile(saved)
      setDraft(draftFrom(saved))
      setProfileMessage({ tone: 'success', text: 'اطلاعات پروفایل ذخیره شد.' })
    } catch (error) {
      if (isMissingSession(error)) void refreshSession()
      const nextErrors: Record<string, string> = {}
      for (const field of PROFILE_FIELDS) {
        const text = fieldText(error, field)
        if (text) nextErrors[field] = text
      }
      setFieldErrors(nextErrors)
      const banner = mutationBanner(error, PROFILE_FIELDS)
      if (banner.length > 0) {
        setProfileMessage({ tone: 'error', text: banner.join(' ') })
      }
    } finally {
      lock.current = false
      setPending(null)
    }
  }

  async function saveLink(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!profile || lock.current) return
    const write = linkWrite(linkDraft)
    if ('error' in write) {
      setLinkFieldErrors({ [write.field]: write.error })
      setLinkMessage(null)
      return
    }
    lock.current = true
    setPending('link')
    setLinkMessage(null)
    setLinkFieldErrors({})
    try {
      const saved = linkDraft.id
        ? await updateProfileLink(linkDraft.id, write.body)
        : await createProfileLink(write.body)
      const synced = await syncProfile(mergeLink(profile, saved))
      setLinkDraft(emptyLink)
      if (!synced) {
        setLinkMessage({
          tone: 'info',
          text: 'لینک ذخیره شد، اما خواندن دوباره پروفایل ممکن نشد.',
        })
      }
    } catch (error) {
      if (isMissingSession(error)) void refreshSession()
      const nextErrors: Record<string, string> = {}
      for (const field of LINK_FIELDS) {
        const text = fieldText(error, field)
        if (text) nextErrors[field] = text
      }
      setLinkFieldErrors(nextErrors)
      const banner = mutationBanner(error, LINK_FIELDS)
      if (banner.length > 0) {
        setLinkMessage({ tone: 'error', text: banner.join(' ') })
      } else if (Object.keys(nextErrors).length === 0) {
        setLinkMessage({ tone: 'error', text: 'ذخیره لینک ممکن نشد.' })
      }
    } finally {
      lock.current = false
      setPending(null)
    }
  }

  async function removeLink(linkId: string) {
    if (!profile || lock.current) return
    lock.current = true
    setPending('link')
    setLinkMessage(null)
    try {
      await deleteProfileLink(linkId)
      const synced = await syncProfile({
        ...profile,
        links: profile.links.filter((item) => item.id !== linkId),
      })
      if (linkDraft.id === linkId) setLinkDraft(emptyLink)
      if (!synced) {
        setLinkMessage({
          tone: 'info',
          text: 'لینک حذف شد، اما خواندن دوباره پروفایل ممکن نشد.',
        })
      }
    } catch (error) {
      if (isMissingSession(error)) void refreshSession()
      setLinkMessage({
        tone: 'error',
        text: mutationBanner(error, [])[0] ?? 'حذف لینک ممکن نشد.',
      })
    } finally {
      lock.current = false
      setPending(null)
    }
  }

  async function saveSkill(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!profile || !selectedStackId || lock.current) return
    lock.current = true
    setPending('skill')
    setSkillMessage(null)
    try {
      const saved = await addProfileSkill(selectedStackId)
      const synced = await syncProfile(mergeSkill(profile, saved))
      setSelectedStackId('')
      if (!synced) {
        setSkillMessage({
          tone: 'info',
          text: 'مهارت ذخیره شد، اما خواندن دوباره پروفایل ممکن نشد.',
        })
      }
    } catch (error) {
      if (isMissingSession(error)) void refreshSession()
      const field = fieldText(error, 'technology_stack_id')
      setSkillMessage({
        tone: 'error',
        text: field || mutationBanner(error, ['technology_stack_id'])[0] || 'ثبت مهارت ممکن نشد.',
      })
    } finally {
      lock.current = false
      setPending(null)
    }
  }

  async function removeSkill(skillId: string) {
    if (!profile || lock.current) return
    lock.current = true
    setPending('skill')
    setSkillMessage(null)
    try {
      await deleteProfileSkill(skillId)
      const synced = await syncProfile({
        ...profile,
        skills: profile.skills.filter((item) => item.id !== skillId),
      })
      if (!synced) {
        setSkillMessage({
          tone: 'info',
          text: 'مهارت حذف شد، اما خواندن دوباره پروفایل ممکن نشد.',
        })
      }
    } catch (error) {
      if (isMissingSession(error)) void refreshSession()
      setSkillMessage({
        tone: 'error',
        text: mutationBanner(error, [])[0] ?? 'حذف مهارت ممکن نشد.',
      })
    } finally {
      lock.current = false
      setPending(null)
    }
  }

  const availableStacks = stacks.filter(
    (stack) => !profile?.skills.some((skill) => skill.technology_stack.id === stack.id),
  )
  const busy = pending !== null

  return (
    <section className="profile-setup" dir="rtl" aria-labelledby="profile-setup-title">
      <header>
        <h1 id="profile-setup-title">تنظیمات پروفایل</h1>
        <p className="profile-setup__hint">
          نام نمایشی، منطقه زمانی، زبان، علاقه‌مندی، لینک و مهارت از اینجا ذخیره می‌شود.
          نقش از صفحه اصلی انتخاب می‌شود و نام کاربری GitHub در Ready Check ثبت می‌شود.
        </p>
      </header>

      {status === 'loading' && <LoadingState message="در حال دریافت پروفایل..." />}

      {status === 'error' && (
        <>
          <Alert tone="error">{loadErrorText(loadError)}</Alert>
          <Button
            type="button"
            onClick={() => {
              setStatus('loading')
              setLoadAttempt((value) => value + 1)
            }}
          >
            تلاش دوباره
          </Button>
        </>
      )}

      {status === 'ready' && profile && (
        <>
          <Card className="profile-setup__section">
            <h2>حساب</h2>
            <dl className="profile-setup__facts">
              <dt>ایمیل</dt>
              <dd className="profile-setup__ltr">{profile.email}</dd>
              <dt>نقش</dt>
              <dd>
                {profile.selected_role ? (
                  profile.selected_role.name
                ) : (
                  <>
                    هنوز انتخاب نشده است.{' '}
                    <Link to="/">انتخاب نقش از صفحه اصلی</Link>
                  </>
                )}
              </dd>
              <dt>نام کاربری GitHub</dt>
              <dd>
                {profile.github_username ? (
                  <span className="profile-setup__ltr">{profile.github_username}</span>
                ) : (
                  'هنوز ثبت نشده است.'
                )}
              </dd>
            </dl>
            <p className="profile-setup__hint">
              نام کاربری GitHub از این صفحه تغییر نمی‌کند. برای پروژه فعال، تغییر حساب
              GitHub با هماهنگی Staff انجام می‌شود.
            </p>
          </Card>

          <Card>
            <form className="profile-setup__section" onSubmit={(event) => void saveProfile(event)} aria-busy={pending === 'profile'}>
              <h2>مشخصات</h2>
              {profileMessage && (
                <Alert tone={profileMessage.tone} role={profileMessage.tone === 'success' ? 'status' : 'alert'}>
                  {profileMessage.text}
                </Alert>
              )}
              <label htmlFor="profile-display-name">نام نمایشی</label>
              <input
                id="profile-display-name"
                name="display_name"
                maxLength={100}
                value={draft.display_name}
                disabled={busy}
                aria-invalid={Boolean(fieldErrors.display_name)}
                aria-describedby={fieldErrors.display_name ? 'profile-display-name-error' : undefined}
                onChange={(event) => updateDraft({ display_name: event.target.value })}
              />
              {fieldErrors.display_name && (
                <p id="profile-display-name-error" className="profile-setup__error">
                  {fieldErrors.display_name}
                </p>
              )}

              <label htmlFor="profile-timezone">منطقه زمانی</label>
              <input
                id="profile-timezone"
                name="timezone"
                dir="ltr"
                maxLength={64}
                spellCheck={false}
                autoComplete="off"
                placeholder="Asia/Tehran"
                value={draft.timezone}
                disabled={busy}
                aria-invalid={Boolean(fieldErrors.timezone)}
                aria-describedby="profile-timezone-hint"
                onChange={(event) => updateDraft({ timezone: event.target.value })}
              />
              <p id="profile-timezone-hint" className="profile-setup__hint">
                نام منطقه زمانی IANA. خالی گذاشتن مجاز است.
              </p>
              {fieldErrors.timezone && <p className="profile-setup__error">{fieldErrors.timezone}</p>}

              <label htmlFor="profile-language">زبان</label>
              <input
                id="profile-language"
                name="language"
                dir="ltr"
                maxLength={35}
                value={draft.language}
                disabled={busy}
                aria-invalid={Boolean(fieldErrors.language)}
                onChange={(event) => updateDraft({ language: event.target.value })}
              />
              {fieldErrors.language && <p className="profile-setup__error">{fieldErrors.language}</p>}

              <fieldset className="profile-setup__section">
                <legend>علاقه‌مندی‌ها</legend>
                <p className="profile-setup__hint">با ذخیره مشخصات ثبت می‌شوند.</p>
                {draft.interests.length === 0 ? (
                  <p>علاقه‌مندی ثبت نشده است.</p>
                ) : (
                  <ul className="profile-setup__chips">
                    {draft.interests.map((interest) => (
                      <li key={interest} className="profile-setup__chip">
                        <span>{interest}</span>
                        <Button
                          type="button"
                          variant="secondary"
                          disabled={busy}
                          aria-label={`حذف علاقه‌مندی ${interest}`}
                          onClick={() => {
                            setInterestError('')
                            updateDraft({
                              interests: draft.interests.filter((item) => item !== interest),
                            })
                          }}
                        >
                          حذف
                        </Button>
                      </li>
                    ))}
                  </ul>
                )}
                <div className="profile-setup__inline">
                  <label className="profile-setup__hint" htmlFor="profile-interest">
                    علاقه‌مندی تازه
                  </label>
                  <input
                    id="profile-interest"
                    maxLength={MAX_INTEREST_LENGTH}
                    value={interestInput}
                    disabled={busy}
                    onChange={(event) => {
                      setInterestInput(event.target.value)
                      setInterestError('')
                    }}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter') {
                        event.preventDefault()
                        addInterest()
                      }
                    }}
                  />
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={busy || draft.interests.length >= MAX_INTERESTS}
                    onClick={addInterest}
                  >
                    افزودن
                  </Button>
                </div>
                {(interestError || fieldErrors.interests) && (
                  <p className="profile-setup__error">{interestError || fieldErrors.interests}</p>
                )}
              </fieldset>

              <div className="profile-setup__actions">
                <Button type="submit" disabled={busy}>
                  {pending === 'profile' ? 'در حال ذخیره...' : 'ذخیره پروفایل'}
                </Button>
              </div>
            </form>
          </Card>

          <Card>
            <div className="profile-setup__section">
              <h2>لینک‌ها</h2>
              {profile.links.length === 0 ? (
                <p className="profile-setup__hint">لینکی ثبت نشده است.</p>
              ) : (
                <ul className="profile-setup__list">
                  {profile.links.map((link) => (
                    <li key={link.id} className="profile-setup__item">
                      <div>
                        <strong>{linkTypeLabel(link.link_type)}</strong>
                        {link.label ? <p>{link.label}</p> : null}
                        <p>
                          <a className="profile-setup__url" href={link.url} rel="noreferrer">
                            {link.url}
                          </a>
                        </p>
                        <p>ترتیب: {link.position}</p>
                      </div>
                      <div className="profile-setup__actions">
                        <Button
                          type="button"
                          variant="secondary"
                          disabled={busy}
                          aria-label={`ویرایش ${link.url}`}
                          onClick={() => {
                            setLinkMessage(null)
                            setLinkFieldErrors({})
                            setLinkDraft({
                              id: link.id,
                              link_type: link.link_type,
                              url: link.url,
                              label: link.label,
                              position: String(link.position),
                            })
                          }}
                        >
                          ویرایش
                        </Button>
                        <Button
                          type="button"
                          variant="danger"
                          disabled={busy}
                          aria-label={`حذف ${link.url}`}
                          onClick={() => void removeLink(link.id)}
                        >
                          حذف
                        </Button>
                      </div>
                    </li>
                  ))}
                </ul>
              )}

              <form className="profile-setup__section" onSubmit={(event) => void saveLink(event)} aria-busy={pending === 'link'}>
                <h2>{linkDraft.id ? 'ویرایش لینک' : 'لینک تازه'}</h2>
                {linkMessage && (
                  <Alert tone={linkMessage.tone === 'error' ? 'error' : 'info'} role={linkMessage.tone === 'error' ? 'alert' : 'status'}>
                    {linkMessage.text}
                  </Alert>
                )}
                <label htmlFor="profile-link-type">نوع لینک</label>
                <select
                  id="profile-link-type"
                  value={linkDraft.link_type}
                  disabled={busy}
                  aria-invalid={Boolean(linkFieldErrors.link_type)}
                  onChange={(event) => {
                    setLinkFieldErrors({})
                    setLinkDraft((current) => ({
                      ...current,
                      link_type: event.target.value as ProfileLinkType | '',
                    }))
                  }}
                >
                  <option value="">نوع لینک را انتخاب کنید</option>
                  {(Object.keys(linkTypeLabels) as ProfileLinkType[]).map((type) => (
                    <option key={type} value={type}>
                      {linkTypeLabels[type]}
                    </option>
                  ))}
                </select>
                {linkFieldErrors.link_type && (
                  <p className="profile-setup__error">{linkFieldErrors.link_type}</p>
                )}

                <label htmlFor="profile-link-url">نشانی لینک</label>
                <input
                  id="profile-link-url"
                  dir="ltr"
                  inputMode="url"
                  maxLength={500}
                  spellCheck={false}
                  value={linkDraft.url}
                  disabled={busy}
                  aria-invalid={Boolean(linkFieldErrors.url)}
                  onChange={(event) => {
                    setLinkFieldErrors({})
                    setLinkDraft((current) => ({ ...current, url: event.target.value }))
                  }}
                />
                {linkFieldErrors.url && <p className="profile-setup__error">{linkFieldErrors.url}</p>}

                <label htmlFor="profile-link-label">برچسب لینک</label>
                <input
                  id="profile-link-label"
                  maxLength={100}
                  value={linkDraft.label}
                  disabled={busy}
                  onChange={(event) =>
                    setLinkDraft((current) => ({ ...current, label: event.target.value }))
                  }
                />

                <label htmlFor="profile-link-position">ترتیب لینک</label>
                <input
                  id="profile-link-position"
                  dir="ltr"
                  inputMode="numeric"
                  value={linkDraft.position}
                  disabled={busy}
                  aria-invalid={Boolean(linkFieldErrors.position)}
                  aria-describedby="profile-link-position-hint"
                  onChange={(event) => {
                    setLinkFieldErrors({})
                    setLinkDraft((current) => ({ ...current, position: event.target.value }))
                  }}
                />
                <p id="profile-link-position-hint" className="profile-setup__hint">
                  اگر خالی بماند، ترتیب ۰ ذخیره می‌شود.
                </p>
                {linkFieldErrors.position && (
                  <p className="profile-setup__error">{linkFieldErrors.position}</p>
                )}

                <div className="profile-setup__actions">
                  <Button type="submit" disabled={busy}>
                    {pending === 'link' ? 'در حال ذخیره...' : linkDraft.id ? 'به‌روزرسانی لینک' : 'ثبت لینک'}
                  </Button>
                  {linkDraft.id && (
                    <Button
                      type="button"
                      variant="secondary"
                      disabled={busy}
                      onClick={() => {
                        setLinkDraft(emptyLink)
                        setLinkFieldErrors({})
                      }}
                    >
                      انصراف از ویرایش
                    </Button>
                  )}
                </div>
              </form>
            </div>
          </Card>

          <Card>
            <form className="profile-setup__section" onSubmit={(event) => void saveSkill(event)}>
              <h2>مهارت‌ها</h2>
              {skillMessage && (
                <Alert tone={skillMessage.tone === 'error' ? 'error' : 'info'} role={skillMessage.tone === 'error' ? 'alert' : 'status'}>
                  {skillMessage.text}
                </Alert>
              )}
              {profile.skills.length === 0 ? (
                <p className="profile-setup__hint">مهارتی ثبت نشده است.</p>
              ) : (
                <ul className="profile-setup__list">
                  {profile.skills.map((skill) => (
                    <li key={skill.id} className="profile-setup__item">
                      <span>{skill.technology_stack.name}</span>
                      <Button
                        type="button"
                        variant="danger"
                        disabled={busy}
                        aria-label={`حذف ${skill.technology_stack.name}`}
                        onClick={() => void removeSkill(skill.id)}
                      >
                        حذف
                      </Button>
                    </li>
                  ))}
                </ul>
              )}

              {stacksError ? (
                <>
                  <Alert tone="error">فهرست مهارت‌ها از سرور دریافت نشد.</Alert>
                  <Button type="button" variant="secondary" disabled={busy} onClick={() => void reloadStacks()}>
                    {pending === 'stacks' ? 'در حال دریافت...' : 'دریافت دوباره فهرست مهارت‌ها'}
                  </Button>
                </>
              ) : availableStacks.length === 0 ? (
                <p className="profile-setup__hint">
                  {stacks.length === 0
                    ? 'مهارت قابل ثبتی در فهرست سرور نیست.'
                    : 'همه مهارت‌های فهرست برای این پروفایل ثبت شده‌اند.'}
                </p>
              ) : (
                <div className="profile-setup__inline">
                  <label htmlFor="profile-skill">مهارت</label>
                  <select
                    id="profile-skill"
                    value={selectedStackId}
                    disabled={busy}
                    onChange={(event) => {
                      setSelectedStackId(event.target.value)
                      setSkillMessage(null)
                    }}
                  >
                    <option value="">مهارت را انتخاب کنید</option>
                    {availableStacks.map((stack) => (
                      <option key={stack.id} value={stack.id}>
                        {stack.name}
                      </option>
                    ))}
                  </select>
                  <Button type="submit" disabled={busy || !selectedStackId}>
                    {pending === 'skill' ? 'در حال ذخیره...' : 'افزودن مهارت'}
                  </Button>
                </div>
              )}
            </form>
          </Card>
        </>
      )}
    </section>
  )
}
