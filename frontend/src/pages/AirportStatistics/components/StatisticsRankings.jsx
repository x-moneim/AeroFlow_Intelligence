import { formatStatistic } from '../../../utils/statisticsDisplay.js'
import styles from './StatisticsRankings.module.css'

export function AirlineRanking({ airlines }) {
  return (
    <section className={styles.panel} aria-label="Airline rankings">
      <h2>Airline rankings</h2>
      {airlines.length === 0 ? (
        <p className={styles.note}>No airline results match this period and filter.</p>
      ) : (
        <>
          <p className={styles.note}>Ordered by delay rate, then average delay.</p>
          <div className={styles.scroll} role="region" aria-label="Airline ranking table" tabIndex={0}>
            <table className={styles.table} aria-label="Published airline performance">
              <thead>
                <tr>
                  <th scope="col">Airline</th>
                  <th scope="col">Scheduled flights</th>
                  <th scope="col">Completed flights</th>
                  <th scope="col">Delayed flights</th>
                  <th scope="col">Delay rate</th>
                  <th scope="col">Average delay</th>
                </tr>
              </thead>
              <tbody>
                {airlines.map((airline) => (
                  <tr key={airline.airline_id}>
                    <th scope="row">
                      {airline.airline_name}
                      <span className={styles.airlineId}>{airline.airline_id}</span>
                    </th>
                    <td>{formatStatistic(airline.total_flights)}</td>
                    <td>{formatStatistic(airline.completed_flights)}</td>
                    <td>{formatStatistic(airline.delayed_flights)}</td>
                    <td>{formatStatistic(airline.delay_rate, '%')}</td>
                    <td>{formatStatistic(airline.average_delay_min, ' min')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  )
}

export function GatePerformance({ gates }) {
  return (
    <section className={styles.panel} aria-label="Gate utilization and occupancy">
      <h2>Gate utilization</h2>
      {gates.length === 0 ? (
        <p className={styles.note}>No gate performance was published for this period.</p>
      ) : (
        <div className={styles.scroll} role="region" aria-label="Gate performance table" tabIndex={0}>
          <table className={styles.table} aria-label="Published gate performance">
            <thead>
              <tr>
                <th scope="col">Gate</th>
                <th scope="col">Assignments</th>
                <th scope="col">Utilization</th>
                <th scope="col">Occupied time</th>
                <th scope="col">Available time</th>
                <th scope="col">Average occupancy</th>
                <th scope="col">Conflicts</th>
              </tr>
            </thead>
            <tbody>
              {gates.map((gate) => (
                <tr key={gate.gate_id}>
                  <th scope="row">{gate.gate_id}</th>
                  <td>{formatStatistic(gate.total_assignments)}</td>
                  <td>{formatStatistic(gate.utilization_rate, '%')}</td>
                  <td>{formatStatistic(gate.occupied_minutes, ' min')}</td>
                  <td>{formatStatistic(gate.available_minutes, ' min')}</td>
                  <td>{formatStatistic(gate.average_occupancy_min, ' min')}</td>
                  <td>{formatStatistic(gate.conflict_count)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
