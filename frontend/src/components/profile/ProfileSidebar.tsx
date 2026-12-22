import { NavLink } from 'react-router-dom'
import collapseIcon from '../../assets/profile/collapse-icon.svg'
import fileIcon from '../../assets/profile/file-icon.svg'
import profileCircle from '../../assets/profile/profile-circle.svg'

type ProfileSidebarProps = {
  expanded: boolean
  onExpand: () => void
  onCollapse: () => void
}

const sections = [
  { to: '/profile', label: 'پروژه های فعلی', end: true },
  { to: '/profile/workspace', label: 'work space', end: false },
  { to: '/profile/ready-check', label: 'ready check', end: false },
  { to: '/profile/setup', label: 'تنظیمات پروفایل', end: true },
] as const

function FileIcon() {
  return (
    <span className="profile-nav__icon">
      <img src={fileIcon} alt="" width={18.8} height={21.8001} />
    </span>
  )
}

export function ProfileSidebar({
  expanded,
  onExpand,
  onCollapse,
}: ProfileSidebarProps) {
  return (
    <aside
      className={
        expanded
          ? 'profile-sidebar profile-sidebar--expanded'
          : 'profile-sidebar'
      }
      aria-label="ناوبری پروفایل"
    >
      <div className="profile-sidebar__header">
        {expanded ? (
          <span className="profile-sidebar__avatar" aria-hidden="true">
            <img src={profileCircle} alt="" width={49} height={49} />
          </span>
        ) : (
          <button
            type="button"
            className="profile-sidebar__avatar"
            aria-expanded={false}
            aria-label="گسترش سایدبار"
            onClick={onExpand}
          >
            <img src={profileCircle} alt="" width={49} height={49} />
          </button>
        )}
        {expanded ? <p className="profile-sidebar__title">پروفایل</p> : null}
        {expanded ? (
          <button
            type="button"
            className="profile-sidebar__collapse"
            aria-label="جمع کردن سایدبار"
            onClick={onCollapse}
          >
            <img src={collapseIcon} alt="" width={30} height={30} />
          </button>
        ) : null}
      </div>

      <nav className="profile-nav" aria-label="بخش‌های پروفایل">
        {sections.map((section) => (
          <NavLink
            key={section.to}
            to={section.to}
            end={section.end}
            className={({ isActive }) =>
              isActive
                ? 'profile-nav__item profile-nav__item--selected'
                : 'profile-nav__item'
            }
            aria-label={section.label}
          >
            <span className="profile-nav__label">{section.label}</span>
            <FileIcon />
          </NavLink>
        ))}
        <button
          type="button"
          className="profile-nav__item profile-nav__item--later"
          disabled
          aria-label="بخش اموزشی .(بعدا اضافه میشه)"
        >
          <span className="profile-nav__label">
            بخش اموزشی .(بعدا اضافه میشه)
          </span>
          <FileIcon />
        </button>
      </nav>
    </aside>
  )
}
