import { Link, NavLink, Outlet, useMatch } from 'react-router'
import styles from './AppLayout.module.css'

const navigation = [
  { to: '/', label: 'Live Radar' },
  { to: '/weather', label: 'Weather Intelligence' },
  { to: '/overview', label: 'Airport Overview' },
  { to: '/statistics', label: 'Airport Statistics' },
]

export default function AppLayout() {
  const isRadar = Boolean(useMatch('/'))

  return (
    <div className={isRadar ? styles.radarLayout : undefined}>
      <header className={styles.header}>
        <div className={styles.headerContent}>
          <Link to="/" className={styles.brand}>
            <span className={styles.brandAccent}>AeroFlow</span> Intelligence
          </Link>
          <nav className={styles.navigation} aria-label="Main navigation">
            {navigation.map(({ to, label }) => (
              <NavLink key={to} to={to} className={styles.navLink}>
                {label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>
      <main className={isRadar ? styles.radarMain : styles.main}>
        <Outlet />
      </main>
    </div>
  )
}
