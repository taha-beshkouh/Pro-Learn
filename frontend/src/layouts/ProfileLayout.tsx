import { useState } from 'react'
import { Link, Outlet } from 'react-router-dom'
import { SessionActions } from '../auth/SessionActions'
import { ProfileSidebar } from '../components/profile/ProfileSidebar'
import '../styles/profile.css'

export function ProfileLayout() {
  const [expanded, setExpanded] = useState(false)

  return (
    <div className="profile-shell" dir="rtl">
      <header className="profile-top">
        <Link className="profile-brand" to="/">
          PROLEARN
        </Link>
        <SessionActions />
      </header>
      <div className="profile-body">
        <ProfileSidebar
          expanded={expanded}
          onExpand={() => setExpanded(true)}
          onCollapse={() => setExpanded(false)}
        />
        <div className="profile-content">
          <Outlet />
        </div>
      </div>
    </div>
  )
}
