import { formatStatistic } from '../../../utils/statisticsDisplay.js'
import styles from './StatisticsKpis.module.css'

export default function StatisticsKpis({ summary }) {
  const metrics = [
    ['Scheduled flights', summary.total_flights],
    ['Completed flights', summary.completed_flights],
    ['Delayed flights', summary.delayed_flights],
    ['Cancelled flights', summary.cancelled_flights],
    ['Average delay', summary.average_delay_min, ' min'],
    ['On-time rate', summary.on_time_rate, '%'],
    ['Delay rate', summary.delay_rate, '%'],
    ['Cancellation rate', summary.cancellation_rate, '%'],
  ]

  return (
    <section aria-label="Historical flight KPIs">
      <h2 className={styles.heading}>Flight performance</h2>
      <dl className={styles.cards}>
        {metrics.map(([label, value, unit]) => (
          <div className={styles.card} key={label}>
            <dt>{label}</dt>
            <dd className={value == null ? styles.unavailable : undefined}>{formatStatistic(value, unit)}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}

export function RecordedWeatherImpact({ impact, delayRate }) {
  const metrics = [
    ['Weather-delayed flights', impact.weather_delayed_flights],
    ['Weather-cancelled flights', impact.weather_cancelled_flights],
    ['Average weather delay', impact.average_weather_delay_min, ' min'],
    ['Weather delay rate', delayRate, '%'],
  ]

  return (
    <section className={styles.weather} aria-label="Recorded weather impact">
      <h2 className={styles.heading}>Recorded weather impact</h2>
      <dl className={styles.weatherMetrics}>
        {metrics.map(([label, value, unit]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd className={value == null ? styles.unavailable : undefined}>{formatStatistic(value, unit)}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
