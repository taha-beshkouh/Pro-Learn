import { Navigate, useParams } from 'react-router-dom'

export function LegacySprintRedirect() {
  const { sprintRunId = '' } = useParams()
  return (
    <Navigate
      to={`/profile/workspace/sprints/${encodeURIComponent(sprintRunId)}`}
      replace
    />
  )
}
