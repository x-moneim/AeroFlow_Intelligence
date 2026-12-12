import styles from './OperationalAlerts.module.css'

export default function OperationalAlerts({ alerts, loading }) {
  let message = 'No operational alerts reported.'
  if (loading) {
    message = 'Loading operational alerts…'
  } else if (!alerts) {
    message = 'Operational alerts are unavailable.'
  }

  return (
    <section className={styles.panel} aria-label="Operational alerts">
      <h2>Operational alerts</h2>
      {alerts?.length > 0 ? (
        <ul className={styles.list}>
          {alerts.map(({ type, message, gate_id, flight_id }, index) => (
            <li
              className={styles.alert}
              data-type={type}
              key={JSON.stringify([type, gate_id, flight_id, message, index])}
            >
              <p>{message}</p>
              {flight_id && <span className={styles.reference}>Flight ID {flight_id}</span>}
            </li>
          ))}
        </ul>
      ) : (
        <p className={styles.note}>{message}</p>
      )}
    </section>
  )
}
