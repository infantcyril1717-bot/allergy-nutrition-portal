import { useEffect } from 'react'
import { Icon } from './Icons'
import './Sidebar.css'

export function Sidebar({
  navItems,
  activePage,
  onSelectPage,
  isOpen,
  onClose,
  careTitle,
  careName,
  careMeta,
  onLogout,
}) {
  useEffect(() => {
    if (!isOpen) return

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        onClose()
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [isOpen, onClose])

  return (
    <>
      <div
        className={`sidebar-backdrop ${isOpen ? 'sidebar-backdrop--visible' : ''}`}
        onClick={onClose}
        aria-hidden="true"
      />
      <aside className={`sidebar ${isOpen ? 'sidebar--open' : ''}`} aria-label="Main navigation">
        <div className="sidebar__header">
          <div className="sidebar__brand">
            <span className="sidebar__logo" aria-hidden="true">
              <Icon name="leaf" size={20} />
            </span>
            <div className="sidebar__brand-text">
              <span className="sidebar__brand-name">NutriSafe</span>
              <span className="sidebar__brand-sub">Allergy-Aware Portal</span>
            </div>
          </div>
          <button
            type="button"
            className="sidebar__close"
            onClick={onClose}
            aria-label="Close navigation menu"
          >
            <Icon name="close" size={18} />
          </button>
        </div>

        <nav className="sidebar__nav">
          <p className="sidebar__section-label">Menu</p>
          <ul className="sidebar__list">
            {navItems.map((item) => {
              const isActive = activePage === item.id
              return (
                <li key={item.id}>
                  <button
                    type="button"
                    className={`sidebar__link ${isActive ? 'sidebar__link--active' : ''}`}
                    onClick={() => {
                      onSelectPage(item.id)
                      onClose()
                    }}
                    aria-current={isActive ? 'page' : undefined}
                  >
                    <Icon name={item.icon} size={18} className="sidebar__icon" />
                    <span>{item.label}</span>
                  </button>
                </li>
              )
            })}
          </ul>
        </nav>

        <div className="sidebar__footer">
          <div className="sidebar__care-card">
            <span className="sidebar__care-tag">{careTitle}</span>
            <p className="sidebar__care-name">{careName}</p>
            <p className="sidebar__care-meta">{careMeta}</p>
          </div>
          {onLogout && (
            <button type="button" className="btn btn--secondary sidebar__logout" onClick={onLogout}>
              <Icon name="logOut" size={16} />
              Sign Out
            </button>
          )}
        </div>
      </aside>
    </>
  )
}
