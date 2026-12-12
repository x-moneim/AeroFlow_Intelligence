import { useState } from 'react'
import { useStatistics } from '../../hooks/useStatistics.js'
import { defaultStatisticsFilters, formatPublicationTime } from '../../utils/statisticsDisplay.js'
import { DelayReasons, StatisticsTraffic } from './components/StatisticsCharts.jsx'
import StatisticsFilters from './components/StatisticsFilters.jsx'
import StatisticsKpis, { RecordedWeatherImpact } from './components/StatisticsKpis.jsx'
import { AirlineRanking, GatePerformance } from './components/StatisticsRankings.jsx'
import styles from './AirportStatistics.module.css'

export default function AirportStatistics() {
  const [filters, setFilters] = useState(defaultStatisticsFilters)
  const { data, status } = useStatistics(filters)
  const publication = formatPublicationTime(data?.updated_at)

  return (
    <>
      <h1 className={styles.heading}>Airport Statistics</h1>
      <div className={styles.dashboard}>
        <StatisticsFilters initialFilters={filters} airlines={data?.airline_performance ?? []} onApply={setFilters} />

        {status === 'loading' && <p className={styles.notice} role="status">Loading airport statistics…</p>}
        {status === 'awaiting-publication' && (
          <p className={styles.notice} role="status">Awaiting pipeline publication</p>
        )}
        {status === 'error' && <p className={styles.notice} role="status">Airport statistics could not be loaded.</p>}

        {data && (
          <>
            <div className={styles.publication}>
              <span>
                Airport-local period <time dateTime={data.period.start_date}>{data.period.start_date}</time>
                {' to '}<time dateTime={data.period.end_date}>{data.period.end_date}</time>
              </span>
              {filters.airlineId && <span>Airline ID {filters.airlineId}</span>}
              <span>Latest publication {publication ? <time dateTime={data.updated_at}>{publication}</time> : 'Unavailable'}</span>
            </div>
            {data.summary.total_flights === 0 && (
              <p className={styles.notice} role="status">No flights match the selected dates and airline filter.</p>
            )}
            <StatisticsKpis summary={data.summary} />
            <StatisticsTraffic dailyTraffic={data.daily_traffic} hourlyTraffic={data.hourly_traffic} />
            <div className={styles.breakdown}>
              <DelayReasons reasons={data.delay_causes} />
              <RecordedWeatherImpact impact={data.weather_impact} delayRate={data.summary.weather_delay_rate} />
            </div>
            <AirlineRanking airlines={data.airline_performance} />
            <GatePerformance gates={data.gate_performance} />
          </>
        )}
      </div>
    </>
  )
}
