import { flightStatuses, formatOverviewNumber, formatOverviewTime } from '../../../utils/airportOverviewDisplay.js'
import styles from './FlightTable.module.css'

const delayLabels = {
  ON_TIME: 'On time',
  DELAYED: 'Delayed',
  UNKNOWN: 'Unknown',
}

function FlightTime({ value }) {
  const time = formatOverviewTime(value)

  return time
    ? <time dateTime={value}>{time}</time>
    : <span className={styles.muted}>Unavailable</span>
}

export default function FlightTable({ result, directionLabel, date }) {
  const { data, status } = result

  return (
    <>
      {status === 'idle' && <p className={styles.note} role="status">Waiting for the airport-local date…</p>}
      {status === 'loading' && <p className={styles.note} role="status">Loading flights…</p>}
      {status === 'unavailable' && (
        <p className={styles.note} role="status">
          The flight list is unavailable.{data && ' Showing the last published list for these filters.'}
        </p>
      )}
      {status === 'error' && (
        <p className={styles.note} role="status">
          {data ? 'Could not refresh flights. Showing the last published list for these filters.' : 'The flight list could not be loaded.'}
        </p>
      )}
      {data && (
        <>
          <p className={styles.context}>
            {data.flights.length === 0
              ? 'No flights match these filters.'
              : `${formatOverviewNumber(data.total)} ${data.total === 1 ? 'flight' : 'flights'}`}
            <span className={styles.muted}>
              {date ? <>Airport-local date <time dateTime={date}>{date}</time></> : 'All airport-local dates'}
            </span>
          </p>
          {data.flights.length > 0 && (
            <div className={styles.scroll} role="region" aria-label={`${directionLabel} flight table`} tabIndex={0}>
              <table className={styles.table} aria-label={`${directionLabel} flights`}>
                <thead>
                  <tr>
                    <th scope="col">Flight</th>
                    <th scope="col">Airline</th>
                    <th scope="col">Origin</th>
                    <th scope="col">Destination</th>
                    <th scope="col">Scheduled (UTC)</th>
                    <th scope="col">Estimated (UTC)</th>
                    <th scope="col">Actual (UTC)</th>
                    <th scope="col">Status</th>
                    <th scope="col">Delay</th>
                    <th scope="col">Gate</th>
                  </tr>
                </thead>
                <tbody>
                  {data.flights.map((flight) => {
                    const minutes = formatOverviewNumber(flight.delay_minutes)

                    return (
                      <tr key={flight.flight_id}>
                        <th scope="row">{flight.flight_number}</th>
                        <td>{flight.airline_name}</td>
                        <td>{flight.origin_airport}</td>
                        <td>{flight.destination_airport}</td>
                        <td><FlightTime value={flight.scheduled_time} /></td>
                        <td><FlightTime value={flight.estimated_time} /></td>
                        <td><FlightTime value={flight.actual_time} /></td>
                        <td><span className={styles.status} data-status={flight.flight_status}>
                          {flightStatuses[flight.flight_status] ?? 'Unknown'}
                        </span></td>
                        <td>
                          <span className={styles.delay} data-delay={flight.delay_status}>
                            {delayLabels[flight.delay_status] ?? 'Unknown'}
                          </span>
                          {minutes !== null && <span className={styles.minutes}>{minutes} min</span>}
                        </td>
                        <td>{flight.gate_id ?? <span className={styles.muted}>Unassigned</span>}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </>
  )
}
