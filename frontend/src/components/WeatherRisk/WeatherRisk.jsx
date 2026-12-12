import styles from './WeatherRisk.module.css'

const labels = new Map([
  ['NORMAL', 'Normal'],
  ['WARNING', 'Warning'],
  ['CRITICAL', 'Critical'],
  ['UNKNOWN', 'Unknown'],
  ['ALLOWED', 'Allowed'],
  ['ON_HOLD', 'On hold'],
])

export function WeatherStatus({ value }) {
  const status = labels.has(value) ? value : 'UNKNOWN'

  return <span className={styles.status} data-status={status}>{labels.get(status)}</span>
}

export default function WeatherRisk({ riskLevel, operations }) {
  return (
    <section className={styles.panel} aria-label="Weather risk and operations">
      <div className={styles.heading}>
        <h2>Weather risk</h2>
        <WeatherStatus value={riskLevel} />
      </div>
      <dl className={styles.operations}>
        <div>
          <dt>Arrivals</dt>
          <dd><WeatherStatus value={operations?.arrivals} /></dd>
        </div>
        <div>
          <dt>Departures</dt>
          <dd><WeatherStatus value={operations?.departures} /></dd>
        </div>
      </dl>
    </section>
  )
}
