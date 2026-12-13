import AffectedFlights from '../../components/AffectedFlights/AffectedFlights.jsx'
import TriggeredWeatherRules from '../../components/TriggeredWeatherRules/TriggeredWeatherRules.jsx'
import WeatherCharts from '../../components/WeatherCharts/WeatherCharts.jsx'
import WeatherMetrics from '../../components/WeatherMetrics/WeatherMetrics.jsx'
import WeatherRisk from '../../components/WeatherRisk/WeatherRisk.jsx'
import { useWeather } from '../../hooks/useWeather.js'
import { formatWeatherValue } from '../../utils/weatherDisplay.js'
import styles from './WeatherIntelligence.module.css'

export default function WeatherIntelligence() {
  const { current, history } = useWeather()
  const observation = current.data?.observation
  const impact = history.data?.impact_summary
  const latestInHistory = history.data?.observations.at(-1)?.timestamp

  return (
    <>
      <h1 className={styles.heading}>Weather Intelligence</h1>
      <div className={styles.dashboard}>
        <div className={styles.current}>
          <WeatherMetrics current={current} latestInHistory={latestInHistory} />
          <WeatherRisk
            riskLevel={observation ? current.data.risk_level : 'UNKNOWN'}
            operations={observation ? current.data.operations : undefined}
          />
        </div>

        <div className={styles.exposure}>
          <TriggeredWeatherRules current={current} />
          <AffectedFlights current={current} />
        </div>

        <WeatherCharts history={history} />

        <section className={styles.impact} aria-label="Recorded weather impact">
          <div className={styles.impactHeading}>
            <h2>Recorded weather impact</h2>
            <span>Past 24 hours</span>
          </div>
          {history.status === 'loading' && <p className={styles.note}>Loading recorded weather impact…</p>}
          {history.status === 'error' && <p className={styles.note}>Recorded weather impact is unavailable.</p>}
          {impact && (
            <dl className={styles.impactMetrics}>
              <div>
                <dt>Delayed flights</dt>
                <dd>{formatWeatherValue(impact.weather_delayed_flights)}</dd>
              </div>
              <div>
                <dt>Cancelled flights</dt>
                <dd>{formatWeatherValue(impact.weather_cancelled_flights)}</dd>
              </div>
              <div>
                <dt>Average delay</dt>
                <dd>{formatWeatherValue(impact.average_weather_delay_min, ' min')}</dd>
              </div>
            </dl>
          )}
        </section>
      </div>
    </>
  )
}
