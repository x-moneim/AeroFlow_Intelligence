import { formatOverviewNumber, formatOverviewTime } from '../../../utils/airportOverviewDisplay.js'
import styles from './AirportKpis.module.css'

const metrics = [
  ['aircraft_at_airport', 'Aircraft at airport'],
  ['aircraft_in_radar', 'Aircraft in radar'],
  ['airborne_aircraft', 'Airborne aircraft'],
  ['daily_arrivals', 'Scheduled arrivals'],
  ['daily_actual_arrivals', 'Actual arrivals'],
  ['daily_departures', 'Scheduled departures'],
  ['daily_actual_departures', 'Actual departures'],
  ['delayed_flights', 'Delayed flights'],
  ['cancelled_flights', 'Cancelled flights'],
]

export default function AirportKpis({ overview }) {
  const { data, status } = overview
  const updated = formatOverviewTime(data?.updated_at)

  return (
    <section className={styles.section} aria-label="Airport operations">
      <div className={styles.header}>
        <h2>Operations</h2>
        {data && (
          <div className={styles.meta}>
            <span>Airport-local date <time dateTime={data.date}>{data.date}</time></span>
            {updated && <span>Updated <time dateTime={data.updated_at}>{updated} UTC</time></span>}
          </div>
        )}
      </div>
      {status === 'loading' && <p className={styles.note} role="status">Loading airport overview…</p>}
      {status === 'unavailable' && (
        <p className={styles.note} role="status">
          Airport overview is unavailable.{data && ' Showing the last published overview.'}
        </p>
      )}
      {status === 'error' && (
        <p className={styles.note} role="status">
          {data ? 'Could not refresh airport overview. Showing the last published overview.' : 'Airport overview could not be loaded.'}
        </p>
      )}
      {status !== 'loading' && (
        <dl className={styles.cards}>
          {metrics.map(([field, label]) => {
            const value = formatOverviewNumber(data?.[field])

            return (
              <div className={styles.card} key={field}>
                <dt>{label}</dt>
                <dd className={value === null ? styles.unavailable : undefined}>{value ?? 'Unavailable'}</dd>
              </div>
            )
          })}
        </dl>
      )}
    </section>
  )
}
