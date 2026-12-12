import styles from './GateStatus.module.css'

const gateStates = new Map([
  ['AVAILABLE', { label: 'Available', style: styles.available }],
  ['RESERVED', { label: 'Reserved', style: styles.reserved }],
  ['OCCUPIED', { label: 'Occupied', style: styles.occupied }],
  ['CONFLICT', { label: 'Conflict', style: styles.conflict }],
])

const unknown = { label: 'Unknown', style: styles.unknown }

export function GateStatusBadge({ status }) {
  const state = gateStates.get(status) ?? unknown

  return (
    <span className={`${styles.badge} ${state.style}`}>
      <span className={styles.dot} aria-hidden="true" />
      {state.label}
    </span>
  )
}

export function GateStatusSummary({ gates }) {
  return (
    <section className={styles.summary} aria-label="Operational gate status">
      <h2 className={styles.heading}>Gates</h2>
      {gates.length === 0 ? (
        <p className={styles.unavailable}>Unavailable</p>
      ) : (
        <ul className={styles.list}>
          {gates.map(({ gate_id, status }) => {
            const state = gateStates.get(status) ?? unknown

            return (
              <li className={`${styles.item} ${state.style}`} key={gate_id}>
                <span className={styles.dot} aria-hidden="true" />
                <span className={styles.gateId}>{gate_id}</span>{' '}
                <span>{state.label}</span>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

export function GateStatusLayer({ gates }) {
  // Offset status dots below the stand labels and parked aircraft.
  return (
    <g className={styles.layer} aria-hidden="true">
      {gates.filter(({ x, y }) => Number.isFinite(x) && Number.isFinite(y)).map(({ gate_id, x, y, status }) => {
        const state = gateStates.get(status) ?? unknown

        return (
          <g key={gate_id} className={state.style} transform={`translate(${x} ${y})`}>
            <line className={styles.leader} x1="0" x2="0" y1="51" y2="70" vectorEffect="non-scaling-stroke" />
            <circle className={styles.marker} cx="0" cy="70" r="18" vectorEffect="non-scaling-stroke" />
          </g>
        )
      })}
    </g>
  )
}
