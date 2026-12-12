import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { formatWeatherTime, formatWeatherValue, weatherFields } from '../../utils/weatherDisplay.js'
import styles from './WeatherCharts.module.css'

const chartFields = ['wind_speed_kmh', 'visibility_km', 'precipitation_mm']
const windowMs = 24 * 60 * 60 * 1000
const axisTick = { fill: 'var(--color-text-muted)', fontSize: 11 }
const utcTick = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'UTC' })

function ObservationTooltip({ active, label, payload, unit }) {
  const value = payload?.[0]?.value
  if (!active || !Number.isFinite(value)) {
    return null
  }

  return (
    <div className={styles.tooltip}>
      <span>{formatWeatherTime(label)}</span>
      <strong>{formatWeatherValue(value, unit)}</strong>
    </div>
  )
}

function WeatherChart({ field, samples, domain }) {
  const { label, unit } = weatherFields[field]
  const hasMeasurements = samples.some((sample) => Number.isFinite(sample[field]))
  const title = `${label} (${unit.trim()})`

  return (
    <article className={styles.chart} aria-label={title}>
      <h3>{title}</h3>
      {hasMeasurements ? (
        <div className={styles.plot}>
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <LineChart data={samples} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} stroke="var(--color-border)" />
              <XAxis
                dataKey="time"
                type="number"
                domain={domain}
                scale="time"
                allowDataOverflow
                tickFormatter={(time) => utcTick.format(time)}
                tick={axisTick}
                tickCount={4}
                tickLine={false}
                axisLine={false}
              />
              <YAxis domain={[0, 'auto']} width={40} tick={axisTick} tickCount={4} tickLine={false} axisLine={false} />
              <Tooltip content={<ObservationTooltip unit={unit} />} isAnimationActive={false} />
              <Line
                type="linear"
                dataKey={field}
                name={label}
                stroke="var(--color-primary)"
                strokeWidth={2}
                dot={{ r: 2, fill: 'var(--color-primary)', strokeWidth: 0 }}
                connectNulls={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <p className={styles.empty}>No published measurements in this window.</p>
      )}
    </article>
  )
}

export default function WeatherCharts({ history }) {
  const samples = (history.data?.observations ?? [])
    .map((observation) => ({ ...observation, time: Date.parse(observation.timestamp) }))
    .filter(({ time }) => Number.isFinite(time))
  const end = Math.max(history.asOf ?? 0, samples.at(-1)?.time ?? 0)
  const domain = [end - windowMs, end]

  return (
    <section className={styles.panel} aria-label="24-hour weather trends">
      <div className={styles.heading}>
        <h2>Weather trends</h2>
        <span>Past 24 hours · UTC</span>
      </div>
      {history.status === 'loading' && <p className={styles.note} role="status">Loading weather history…</p>}
      {history.status === 'error' && <p className={styles.note} role="status">Weather history could not be loaded.</p>}
      {history.status === 'ready' && (
        <div className={styles.grid}>
          {chartFields.map((field) => <WeatherChart key={field} field={field} samples={samples} domain={domain} />)}
        </div>
      )}
    </section>
  )
}
