import { useEffect, useId, useRef } from 'react'
import { formatFlightLabel } from '../../utils/flightDisplay.js'
import styles from './LiveRadar.module.css'

export default function AircraftList({ aircraft, flights, selectedId, onSelect, emptyMessage }) {
  const headingId = useId()
  const selectedRow = useRef(null)

  useEffect(() => {
    selectedRow.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [selectedId])

  return (
    <aside className={styles.aircraftPanel} aria-labelledby={headingId}>
      <header className={styles.aircraftHeader}>
        <h2 id={headingId}>Aircraft in radar</h2>
        {!emptyMessage && <span className={styles.aircraftCount}>{aircraft.length}</span>}
      </header>
      {emptyMessage || aircraft.length === 0 ? (
        <p className={styles.empty} role="status">{emptyMessage ?? 'No aircraft in radar.'}</p>
      ) : (
        <ul className={styles.aircraftList}>
          {aircraft.map((target) => {
            const result = flights.get(target.flight_id)
            const details = result?.data
            const flight = details?.flight
            const selected = target.aircraft_id === selectedId
            const gate = target.gate_id ?? flight?.gate_id

            return (
              <li key={target.aircraft_id}>
                <button
                  type="button"
                  className={styles.aircraftRow}
                  aria-pressed={selected}
                  ref={selected ? selectedRow : undefined}
                  onClick={() => onSelect(target)}
                >
                  <span className={styles.aircraftRowHeading}>
                    <strong className={styles.aircraftId}>{flight?.flight_number ?? target.aircraft_id}</strong>
                    <span className={styles.aircraftStatus} data-status={details?.status}>
                      {formatFlightLabel(details?.status ?? target.flight_phase)}
                    </span>
                  </span>
                  <span className={styles.airline}>{details?.airline.name
                    ?? (result?.error ? 'Airline unavailable' : 'Loading airline…')}</span>
                  {(flight || gate) && (
                    <span className={styles.aircraftInfo}>
                      {flight && <span>{flight.origin_airport} → {flight.destination_airport}</span>}
                      {gate && <span>Gate {gate}</span>}
                    </span>
                  )}
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </aside>
  )
}
