import { useId } from 'react'
import { formatFlightLabel } from '../../utils/flightDisplay.js'
import { GateStatusBadge } from '../GateStatus/GateStatus.jsx'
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

function formatMeasurement(value, unit) {
  return Number.isFinite(value) ? `${measurement.format(value)}${unit}` : null
}

function formatDelay(status, minutes) {
  const label = formatFlightLabel(status)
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

export default function FlightDetails({ className, aircraft, details, track, gateStatus, onClose }) {
  const headingId = useId()
  const data = details.data
  const flight = data?.flight
  const isArrival = flight?.direction === 'ARRIVAL'
  const gate = aircraft.gate_id ?? flight?.gate_id

  return (
    <aside className={`${styles.panel} ${className}`} aria-labelledby={headingId}>
      <header className={styles.header}>
        <div>
          <h2 id={headingId}>{flight?.flight_number ?? aircraft.aircraft_id}</h2>
          {flight && (
            <p className={styles.route}>
              {flight.origin_airport} → {flight.destination_airport} · {formatFlightLabel(flight.direction)}
            </p>
          )}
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

        <section className={styles.section}>
          <h3>Operations</h3>
          <Fields rows={[
            ['Flight status', formatFlightLabel(data?.status)],
            ['Delay', formatDelay(data?.delay_status, data?.delay_minutes)],
            ['Assigned gate', gate],
            ['Gate status', gateStatus ? <GateStatusBadge status={gateStatus} /> : null],
          ]} />
        </section>

        {flight && (
          <>
            <section className={styles.section}>
              <h3>Flight times (UTC)</h3>
              <Fields rows={[
                ['Scheduled departure', formatTime(flight.scheduled_departure)],
                ['Scheduled arrival', formatTime(flight.scheduled_arrival)],
                [isArrival ? 'Estimated arrival' : 'Estimated departure', formatTime(data.estimated_time)],
                [isArrival ? 'Actual arrival' : 'Actual departure',
                  formatTime(isArrival ? data.actual_arrival : data.actual_departure)],
              ]} />
            </section>
            <section className={styles.section}>
              <h3>Aircraft</h3>
              <Fields rows={[
                ['Airline', `${data.airline.name} (${data.airline.code})`],
                ['Registration', data.aircraft.registration],
                ['Model', data.aircraft.model],
                ['Passengers / capacity', `${flight.passenger_count} / ${data.aircraft.passenger_capacity}`],
              ]} />
            </section>
          </>
        )}

        <section className={styles.section}>
          <h3>Live tracking</h3>
          <Fields rows={[
            ['Flight phase', formatFlightLabel(aircraft.flight_phase)],
            ['Movement', aircraft.on_ground ? 'On ground' : 'Airborne'],
            ['Speed', formatMeasurement(aircraft.speed_kmh, ' km/h')],
            ['Altitude', formatMeasurement(aircraft.altitude_m, ' m')],
            ['Heading', formatMeasurement(aircraft.heading_deg, '°')],
            ['Observed (UTC)', formatTime(aircraft.timestamp)],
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
