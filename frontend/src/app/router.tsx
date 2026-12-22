import { createBrowserRouter, Navigate, type RouteObject } from 'react-router-dom'
import { ProtectedRoute } from '../auth/ProtectedRoute'
import { ParticipationRoute } from '../auth/ParticipationRoute'
import { LegacySprintRedirect } from './LegacySprintRedirect'
import { AppLayout } from '../layouts/AppLayout'
import { ProfileLayout } from '../layouts/ProfileLayout'
import { PublicLayout } from '../layouts/PublicLayout'
import { CurrentProjectPage } from '../pages/CurrentProjectPage'
import { HomePage } from '../pages/HomePage'
import { LoginPage } from '../pages/LoginPage'
import { NotFoundPage } from '../pages/NotFoundPage'
import { ProfileSetupPage } from '../pages/ProfileSetupPage'
import { ProjectCatalogPage } from '../pages/ProjectCatalogPage'
import { ProjectDetailPage } from '../pages/ProjectDetailPage'
import { ProjectStackSelectionPage } from '../pages/ProjectStackSelectionPage'
import { ReadyCheckPage } from '../pages/ReadyCheckPage'
import { RegisterPage } from '../pages/RegisterPage'
import { SprintDetailPage } from '../pages/SprintDetailPage'
import { StaffFormationPage } from '../pages/StaffFormationPage'
import { WorkspacePage } from '../pages/WorkspacePage'

export const appRoutes: RouteObject[] = [
  {
    element: <PublicLayout />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
      { path: '/projects', element: <ProjectCatalogPage /> },
      {
        path: '/projects/:projectVersionId',
        element: <ProjectDetailPage />,
      },
      {
        element: <ParticipationRoute />,
        children: [{ path: '/projects/:projectVersionId/stack-selection', element: <ProjectStackSelectionPage /> }],
      },
    ],
  },
  {
    element: <ProtectedRoute />,
    children: [
      {
        element: <ProfileLayout />,
        children: [
          { path: 'profile', element: <CurrentProjectPage /> },
          { path: 'profile/workspace', element: <WorkspacePage /> },
          {
            path: 'profile/workspace/sprints/:sprintRunId',
            element: <SprintDetailPage />,
          },
          { path: 'profile/ready-check', element: <ReadyCheckPage /> },
          { path: 'profile/setup', element: <ProfileSetupPage /> },
          { path: 'dashboard', element: <Navigate to="/profile" replace /> },
          { path: 'workspace', element: <Navigate to="/profile/workspace" replace /> },
          {
            path: 'workspace/sprints/:sprintRunId',
            element: <LegacySprintRedirect />,
          },
          { path: 'ready-check', element: <Navigate to="/profile/ready-check" replace /> },
        ],
      },
      {
        element: <AppLayout />,
        children: [
          { path: 'staff/formations', element: <StaffFormationPage /> },
        ],
      },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
]

export function createAppRouter() {
  return createBrowserRouter(appRoutes)
}

export const appRouter = createAppRouter()
