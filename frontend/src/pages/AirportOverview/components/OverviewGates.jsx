import { GateStatusBadge } from '../../../components/GateStatus/GateStatus.jsx'
import styles from './OverviewGates.module.css'

export default function OverviewGates({ gates, loading }) {
  return (
    <section className={styles.panel} aria-label="Operational gate status">
      <h2>Gates</h2>
      {gates?.length > 0 ? (
        <ul className={styles.gates}>
          {gates.map(({ gate_id, status, aircraft_id, flight_id }) => (
            <li className={styles.gate} key={gate_id}>
              <div className={styles.heading}>
                <span>{gate_id}</span>
                <GateStatusBadge status={status} />
              </div>
              {(aircraft_id || flight_id) && (
                <dl className={styles.assignment}>
                  {aircraft_id && <div><dt>Aircraft ID</dt><dd>{aircraft_id}</dd></div>}
                  {flight_id && <div><dt>Flight ID</dt><dd>{flight_id}</dd></div>}
                </dl>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className={styles.note}>{loading ? 'Loading gate statuses…' : 'Gate status is unavailable.'}</p>
      )}
    </section>
  )
}
