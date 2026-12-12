import { formatWeatherTime, formatWeatherValue, weatherFields } from '../../utils/weatherDisplay.js'
import styles from './WeatherMetrics.module.css'

export default function WeatherMetrics({ current, latestInHistory }) {
  const observation = current.data?.observation

  return (
    <section className={styles.panel} aria-label="Current observations">
      <h2>Current observations</h2>
      {observation ? (
        <p className={styles.note}>
          Observed <time dateTime={observation.timestamp}>{formatWeatherTime(observation.timestamp)}</time>
        </p>
      ) : (
        <div className={styles.empty}>
          {current.status === 'loading' && <p role="status">Loading current weather…</p>}
          {current.status === 'error' && <p role="status">Current weather could not be loaded.</p>}
          {current.status === 'ready' && <p role="status">No fresh observation is available.</p>}
          {latestInHistory && (
            <p>Latest in the 24-hour history <time dateTime={latestInHistory}>{formatWeatherTime(latestInHistory)}</time></p>
          )}
        </div>
      )}
      {current.status === 'ready' && (
        <dl className={styles.grid}>
          {Object.entries(weatherFields).map(([field, { label, unit }]) => (
            <div className={styles.metric} key={field}>
              <dt>{label}</dt>
              <dd>{field === 'weather_condition'
                ? observation?.weather_condition?.trim() || 'Unavailable'
                : formatWeatherValue(observation?.[field], unit)}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  )
}
