import { isMissingSession } from './auth'
import { ApiError, apiClient } from './client'
import { API_ENDPOINTS } from './endpoints'
import type {
  ProfileLinkResponse,
  ProfileLinkWriteRequest,
  ProfileUpdateRequest,
  TechnologyStack,
  UserProfileResponse,
  UserSkillResponse,
} from './types'

export function loadCurrentProfile(signal?: AbortSignal) {
  return apiClient.get<UserProfileResponse>(API_ENDPOINTS.profiles.current, {
    signal,
  })
}

export function profileUpdateBody(input: ProfileUpdateRequest): ProfileUpdateRequest {
  return {
    display_name: input.display_name.trim(),
    timezone: input.timezone.trim(),
    language: input.language.trim(),
    interests: input.interests
      .map((interest) => interest.trim())
      .filter((interest) => interest.length > 0),
  }
}

export function updateCurrentProfile(
  changes: ProfileUpdateRequest,
  signal?: AbortSignal,
) {
  return apiClient.patch<UserProfileResponse>(
    API_ENDPOINTS.profiles.current,
    profileUpdateBody(changes),
    { signal },
  )
}

export function createProfileLink(
  body: ProfileLinkWriteRequest,
  signal?: AbortSignal,
) {
  return apiClient.post<ProfileLinkResponse>(API_ENDPOINTS.profiles.links, body, {
    signal,
  })
}

export function updateProfileLink(
  linkId: string,
  body: ProfileLinkWriteRequest,
  signal?: AbortSignal,
) {
  return apiClient.patch<ProfileLinkResponse>(
    API_ENDPOINTS.profiles.link(linkId),
    body,
    { signal },
  )
}

export function deleteProfileLink(linkId: string, signal?: AbortSignal) {
  return apiClient.delete<void>(API_ENDPOINTS.profiles.link(linkId), { signal })
}

export function loadTechnologyStacks(signal?: AbortSignal) {
  return apiClient.get<TechnologyStack[]>(API_ENDPOINTS.profiles.technologyStacks, {
    signal,
  })
}

export function addProfileSkill(technologyStackId: string, signal?: AbortSignal) {
  return apiClient.post<UserSkillResponse>(
    API_ENDPOINTS.profiles.skills,
    { technology_stack_id: technologyStackId },
    { signal },
  )
}

export function deleteProfileSkill(skillId: string, signal?: AbortSignal) {
  return apiClient.delete<void>(API_ENDPOINTS.profiles.skill(skillId), { signal })
}

function collectMessages(value: unknown): string[] {
  if (typeof value === 'string') {
    const text = value.trim()
    return text ? [text] : []
  }
  if (Array.isArray(value)) return value.flatMap(collectMessages)
  if (value && typeof value === 'object') {
    return Object.values(value).flatMap(collectMessages)
  }
  return []
}

export function profileErrorMessages(error: unknown): string[] {
  if (!(error instanceof ApiError)) {
    return ['ارتباط با سرور برقرار نشد. اتصال اینترنت را بررسی و دوباره تلاش کنید.']
  }
  if (isMissingSession(error)) {
    return ['نشست شما پایان یافته است. برای ادامه دوباره وارد شوید.']
  }
  const messages = collectMessages(error.data)
  if (messages.length > 0) return messages
  if (error.status === 404) return ['اطلاعات پروفایل پیدا نشد.']
  if (error.status === 403) return ['اجازه این تغییر برای حساب شما وجود ندارد.']
  return ['ذخیره اطلاعات پروفایل ممکن نشد.']
}

export function profileFieldMessages(error: unknown, field: string): string[] {
  if (
    !(error instanceof ApiError) ||
    !error.data ||
    typeof error.data !== 'object' ||
    Array.isArray(error.data) ||
    !Object.prototype.hasOwnProperty.call(error.data, field)
  ) {
    return []
  }
  return collectMessages((error.data as Record<string, unknown>)[field])
}
