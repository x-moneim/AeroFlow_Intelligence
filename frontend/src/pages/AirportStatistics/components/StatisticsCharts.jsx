import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { formatStatistic, formatStatisticsDate } from '../../../utils/statisticsDisplay.js'
import styles from './StatisticsCharts.module.css'

const axisTick = { fill: 'var(--color-text-muted)', fontSize: 11 }
const cursor = { fill: 'var(--color-border)', opacity: 0.4 }
const reasonLabels = {
  WEATHER: 'Weather',
  TECHNICAL: 'Technical',
  GATE_CONFLICT: 'Gate conflict',
  OTHER: 'Other',
  UNKNOWN: 'Unknown',
}

function formatHour(hour) {
  return `${String(hour).padStart(2, '0')}:00`
}

function formatReason(reason) {
  return reasonLabels[reason] ?? 'Unknown'
}

function ChartTooltip({ active, label, payload, labelFormatter }) {
  if (!active || !payload?.length) {
    return null
  }

  const totalDelay = payload[0].payload?.total_delay_min

  return (
    <div className={styles.tooltip}>
      <strong>{labelFormatter ? labelFormatter(label) : label}</strong>
      <dl>
        {payload.map(({ dataKey, name, value }) => (
          <div key={dataKey}><dt>{name}</dt><dd>{formatStatistic(value)}</dd></div>
        ))}
        {Number.isFinite(totalDelay) && <div><dt>Total delay</dt><dd>{formatStatistic(totalDelay, ' min')}</dd></div>}
      </dl>
    </div>
  )
}

function TrafficChart({ title, hint, data, field, tickFormatter, labelFormatter, empty }) {
  return (
    <section className={styles.panel} aria-label={title}>
      <h2>{title}</h2>
      <p className={styles.hint}>{hint}</p>
      {data.length === 0 ? <p className={styles.empty}>{empty}</p> : (
        <div className={styles.plot}>
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <BarChart data={data} margin={{ top: 8, right: 10, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} stroke="var(--color-border)" />
              <XAxis
                dataKey={field}
                tickFormatter={tickFormatter}
                tick={axisTick}
                tickLine={false}
                axisLine={false}
                minTickGap={12}
              />
              <YAxis allowDecimals={false} width={42} tick={axisTick} tickLine={false} axisLine={false} />
              <Tooltip
                content={<ChartTooltip />}
                labelFormatter={labelFormatter}
                cursor={cursor}
                isAnimationActive={false}
              />
              <Legend iconType="square" formatter={(name) => <span className={styles.legendLabel}>{name}</span>} />
              <Bar
                name="Arrivals"
                dataKey="arrivals"
                stackId="traffic"
                fill="var(--color-primary)"
                maxBarSize={26}
                isAnimationActive={false}
              />
              <Bar
                name="Departures"
                dataKey="departures"
                stackId="traffic"
                fill="var(--color-success)"
                maxBarSize={26}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  )
}

export function StatisticsTraffic({ dailyTraffic, hourlyTraffic }) {
  return (
    <div className={styles.traffic}>
      <TrafficChart
        title="Daily traffic"
        hint="Scheduled arrivals and departures by airport-local date"
        data={dailyTraffic}
        field="date"
        tickFormatter={formatStatisticsDate}
        empty="No daily traffic was published for this period."
      />
      <TrafficChart
        title="Hourly traffic peaks"
        hint="Actual movements by airport-local hour"
        data={hourlyTraffic}
        field="hour"
        tickFormatter={formatHour}
        labelFormatter={formatHour}
        empty="No hourly movements were published for this period."
      />
    </div>
  )
}

export function DelayReasons({ reasons }) {
  return (
    <section className={styles.panel} aria-label="Delay reasons">
      <h2>Delay reasons</h2>
      {reasons.length === 0 ? <p className={styles.empty}>No recorded delay reasons for this period.</p> : (
        <div className={styles.plot}>
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <BarChart layout="vertical" data={reasons} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
              <CartesianGrid horizontal={false} stroke="var(--color-border)" />
              <XAxis type="number" allowDecimals={false} tick={axisTick} tickLine={false} axisLine={false} />
              <YAxis type="category" dataKey="reason" tickFormatter={formatReason} width={86} tick={axisTick} tickLine={false} axisLine={false} />
              <Tooltip
                content={<ChartTooltip />}
                labelFormatter={formatReason}
                cursor={cursor}
                isAnimationActive={false}
              />
              <Bar
                name="Delayed flights"
                dataKey="flight_count"
                fill="var(--color-warning)"
                maxBarSize={22}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  )
}
