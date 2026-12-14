import { Link, NavLink, Outlet, useMatch } from 'react-router'
import WeatherEnforcementToggle from '../components/WeatherEnforcementToggle/WeatherEnforcementToggle.jsx'
import { useWeatherEnforcement } from '../hooks/useWeatherEnforcement.js'
import styles from './AppLayout.module.css'

const navigation = [
  { to: '/', label: 'Live Radar' },
  { to: '/weather', label: 'Weather Intelligence' },
  { to: '/overview', label: 'Airport Overview' },
  { to: '/statistics', label: 'Airport Statistics' },
]

export default function AppLayout() {
  const isRadar = Boolean(useMatch('/'))
  const weatherEnforcement = useWeatherEnforcement()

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
          <WeatherEnforcementToggle className={styles.weatherControl} setting={weatherEnforcement} />
        </div>
      </header>
      <main className={isRadar ? styles.radarMain : styles.main}>
        <Outlet context={weatherEnforcement} />
      </main>
    </div>
  )
}
