import { formatWeatherLabel, formatWeatherValue, weatherFields } from '../../utils/weatherDisplay.js'
import { WeatherStatus } from '../WeatherRisk/WeatherRisk.jsx'
import styles from './TriggeredWeatherRules.module.css'

export default function TriggeredWeatherRules({ current }) {
  const rules = current.data?.triggered_rules ?? []

  return (
    <section className={styles.panel} aria-label="Triggered weather rules">
      <h2>Triggered rules</h2>
      {current.status === 'loading' && <p className={styles.note}>Loading triggered rules…</p>}
      {current.status === 'error' && <p className={styles.note}>Triggered rules are unavailable.</p>}
      {current.status === 'ready' && rules.length === 0 && (
        <p className={styles.note}>No triggered rules reported.</p>
      )}
      {rules.length > 0 && (
        <div className={styles.tableScroll}>
          <table className={styles.table} aria-label="Triggered weather rules and thresholds">
            <thead>
              <tr>
                <th scope="col">Rule</th>
                <th scope="col">Observed</th>
                <th scope="col">Threshold</th>
                <th scope="col">Severity</th>
              </tr>
            </thead>
            <tbody>
              {rules.map(({ rule_id, parameter, observed_value, threshold, severity }) => {
                const field = weatherFields[parameter]

                return (
                  <tr key={rule_id}>
                    <th scope="row">
                      {field?.label ?? formatWeatherLabel(parameter)}
                      <span className={styles.ruleId}>{rule_id}</span>
                    </th>
                    <td>{formatWeatherValue(observed_value, field?.unit)}</td>
                    <td>{formatWeatherValue(threshold, field?.unit)}</td>
                    <td><WeatherStatus value={severity} /></td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
