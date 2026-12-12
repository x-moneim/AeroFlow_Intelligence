import { formatWeatherLabel } from '../../utils/weatherDisplay.js'
import { WeatherStatus } from '../WeatherRisk/WeatherRisk.jsx'
import styles from './AffectedFlights.module.css'

export default function AffectedFlights({ current }) {
  const flights = current.data?.affected_flights ?? []

  return (
    <section className={styles.panel} aria-label="Potentially affected flights">
      <h2>Potentially affected flights</h2>
      {current.status === 'loading' && <p className={styles.note}>Loading potential weather exposure…</p>}
      {current.status === 'error' && <p className={styles.note}>Potential weather exposure is unavailable.</p>}
      {current.status === 'ready' && flights.length === 0 && (
        <p className={styles.note}>No potentially affected flights reported.</p>
      )}
      {flights.length > 0 && (
        <div className={styles.tableScroll}>
          <table className={styles.table} aria-label="Published potential weather exposure">
            <thead>
              <tr>
                <th scope="col">Flight</th>
                <th scope="col">Direction</th>
                <th scope="col">Risk</th>
                <th scope="col">Reason</th>
              </tr>
            </thead>
            <tbody>
              {flights.map(({ flight_id, flight_number, direction, risk_level, reason }) => (
                <tr key={flight_id}>
                  <th scope="row">{flight_number}</th>
                  <td>{formatWeatherLabel(direction)}</td>
                  <td><WeatherStatus value={risk_level} /></td>
                  <td>{formatWeatherLabel(reason)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
