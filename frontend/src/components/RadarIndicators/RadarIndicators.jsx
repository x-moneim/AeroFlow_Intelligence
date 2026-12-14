import styles from './RadarIndicators.module.css'

const utcTime = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  timeZone: 'UTC',
  timeZoneName: 'short',
})

const connectionLabels = {
  connecting: 'Connecting',
  connected: 'Connected',
  reconnecting: 'Reconnecting',
}

export default function RadarIndicators({ snapshot, connection, initialRequestFailed }) {
  const aircraft = snapshot?.aircraft
  const onGround = aircraft?.filter(({ on_ground }) => on_ground).length
  const counts = [
    ['Aircraft in radar', aircraft?.length],
    ['Airborne', aircraft ? aircraft.length - onGround : null],
    ['On ground', onGround],
  ]
  const updatedAt = snapshot?.updated_at
  const timestamp = Date.parse(updatedAt)
  let dataNote = ''

  if (!snapshot) {
    dataNote = initialRequestFailed ? 'Radar data unavailable' : 'Waiting for radar data'
  } else if (connection === 'reconnecting') {
    dataNote = 'Showing the last snapshot'
  }

  return (
    <section className={styles.indicators} aria-label="Radar indicators">
      <dl className={styles.counts}>
        {counts.map(([label, count]) => (
          <div className={styles.metric} key={label}>
            <dt>{label}</dt>
            <dd>{count ?? <span className={styles.note}>Unavailable</span>}</dd>
          </div>
        ))}
      </dl>

      <div className={styles.meta}>
        <p className={styles.connection} role="status">
          <span className={styles[connection]}>{connectionLabels[connection]}</span>
          {dataNote && <span className={styles.note}>{dataNote}</span>}
        </p>
        <div className={styles.update}>
          <span className={styles.label}>Last simulation update</span>
          {Number.isFinite(timestamp) ? (
            <time dateTime={updatedAt}>{utcTime.format(timestamp)}</time>
          ) : (
            <span>Unavailable</span>
          )}
        </div>
      </div>
    </section>
  )
}
