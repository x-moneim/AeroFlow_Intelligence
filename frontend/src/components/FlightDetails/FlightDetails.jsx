import { useId } from 'react'
import styles from './FlightDetails.module.css'

const utcTime = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'UTC',
})

const measurement = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 3 })

function formatTime(value) {
  const timestamp = Date.parse(value)
  return Number.isFinite(timestamp) ? utcTime.format(timestamp) : null
}

function formatStatus(value) {
  if (!value) {
    return null
  }

  const text = value.toLowerCase().replaceAll('_', ' ')
  return text[0].toUpperCase() + text.slice(1)
}

function formatMeasurement(value, unit) {
  return Number.isFinite(value) ? `${measurement.format(value)}${unit}` : null
}

function formatDelay(status, minutes) {
  const label = formatStatus(status)
  const delay = formatMeasurement(minutes, ' min')
  return delay && label ? `${label} (${delay})` : delay ?? label
}

function Fields({ rows }) {
  return (
    <dl className={styles.fields}>
      {rows.map(([label, value]) => (
        <div className={styles.field} key={label}>
          <dt>{label}</dt>
          <dd>{value ?? '—'}</dd>
        </div>
      ))}
    </dl>
  )
}

export default function FlightDetails({ aircraft, details, track, onClose }) {
  const headingId = useId()
  const flight = details.data?.flight
  const estimatedLabel = flight?.direction === 'ARRIVAL' ? 'Estimated arrival (UTC)' : 'Estimated departure (UTC)'

  return (
    <aside className={styles.panel} aria-labelledby={headingId}>
      <header className={styles.header}>
        <div>
          <h2 id={headingId}>{flight ? `Flight ${flight.flight_number}` : 'Flight details'}</h2>
          {flight && <p className={styles.route}>{flight.origin_airport} to {flight.destination_airport}</p>}
        </div>
        <button type="button" className={styles.close} onClick={onClose} aria-label="Close flight details">
          Close
        </button>
      </header>

      <div className={styles.body}>
        {details.error && (
          <p className={styles.notice} role="status">
            {flight ? 'Could not refresh flight details. Showing the last response.' : 'Could not load flight details.'}
          </p>
        )}
        {!flight && !details.error && <p className={styles.notice} role="status">Loading flight details…</p>}
        {flight && (
          <Fields rows={[
            ['Aircraft model', details.data.aircraft.model],
            ['Airline', details.data.airline.name],
            ['Scheduled departure (UTC)', formatTime(flight.scheduled_departure)],
            ['Scheduled arrival (UTC)', formatTime(flight.scheduled_arrival)],
            [estimatedLabel, formatTime(details.data.estimated_time)],
            ['Delay', formatDelay(details.data.delay_status, details.data.delay_minutes)],
            ['Status', formatStatus(details.data.status)],
          ]} />
        )}

        <section className={styles.section}>
          <h3>Live tracking</h3>
          <Fields rows={[
            ['Speed', formatMeasurement(aircraft.speed_kmh, ' km/h')],
            ['Altitude', formatMeasurement(aircraft.altitude_m, ' m')],
            ['Heading', formatMeasurement(aircraft.heading_deg, '°')],
            ['Flight phase', formatStatus(aircraft.flight_phase)],
            ['Assigned gate', aircraft.gate_id ?? flight?.gate_id],
          ]} />
        </section>

        <section className={styles.section}>
          <h3>Flight tracks</h3>
          {track.error && (
            <p className={styles.notice} role="status">
              {track.data ? 'Could not refresh tracks. Showing the last response.' : 'Could not load flight tracks.'}
            </p>
          )}
          {!track.data && !track.error && <p className={styles.notice} role="status">Loading flight tracks…</p>}
          {track.data && (
            <ul className={styles.legend}>
              <li>
                {track.data.planned_route.length > 0
                  ? <><span className={styles.planned} aria-hidden="true" />Planned route</>
                  : 'No planned route available'}
              </li>
              <li>
                {track.data.actual_track.length > 0
                  ? <><span className={styles.recorded} aria-hidden="true" />Recorded track</>
                  : 'No recorded track available'}
              </li>
            </ul>
          )}
        </section>
      </div>
    </aside>
  )
}
