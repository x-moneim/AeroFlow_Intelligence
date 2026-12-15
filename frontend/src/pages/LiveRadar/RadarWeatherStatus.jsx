import { useCurrentWeather } from '../../hooks/useWeather.js'
import { formatWeatherLabel, weatherFields } from '../../utils/weatherDisplay.js'
import styles from './LiveRadar.module.css'

const directions = ['arrivals', 'departures']

function movementLabel(movements) {
  return formatWeatherLabel(movements.join(' and '))
}

export default function RadarWeatherStatus({ setting }) {
  const current = useCurrentWeather()
  const operations = current.data?.operations
  const held = directions.filter((direction) => operations?.[direction] === 'ON_HOLD')
  const unknown = directions.filter((direction) => !operations?.[direction] || operations[direction] === 'UNKNOWN')
  let title
  let message
  let level

  if (setting.enabled === false) {
    title = setting.error ? 'Weather restrictions bypassed · last confirmed' : 'Weather restrictions bypassed'
    message = 'Real weather analysis remains active.'
    level = 'bypassed'
  } else if (held.length) {
    const enforced = setting.enabled === true && !setting.error
    const criticalParameters = new Set(current.data.triggered_rules
      .filter(({ severity }) => severity === 'CRITICAL')
      .map(({ parameter }) => weatherFields[parameter]?.label ?? formatWeatherLabel(parameter)))
    title = enforced ? `${movementLabel(held)} suspended` : `${movementLabel(held)} on published weather hold`
    message = criticalParameters.size
      ? `Critical weather rules triggered for ${[...criticalParameters].join(', ').toLowerCase()}.`
      : 'Published weather decisions report a critical weather hold.'
    level = 'hold'
  } else if (current.status !== 'loading' && unknown.length) {
    title = `Weather decisions unavailable for ${unknown.join(' and ')}`
    message = 'The simulator retains its last known decisions when available.'
    level = 'unknown'
  }

  return (
    <div className={styles.weatherStatus} data-level={level} role="status">
      {title && <><strong>{title}</strong>{' '}<span>{message}</span></>}
    </div>
  )
}
