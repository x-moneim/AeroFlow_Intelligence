import { useId, useState } from 'react'
import styles from './WeatherEnforcementToggle.module.css'

export default function WeatherEnforcementToggle({ className, setting }) {
  const { enabled, pending, error, toggle } = setting
  const descriptionId = useId()
  const [tooltipDismissed, setTooltipDismissed] = useState(false)
  const known = enabled !== null
  const mode = enabled ? 'on' : known ? 'off' : 'unknown'
  const description = enabled === true
    ? 'Weather enforcement is enabled. The simulator applies weather movement restrictions.'
    : enabled === false
      ? 'Weather enforcement is disabled. The simulator bypasses weather restrictions. Real weather analysis stays active.'
      : pending ? 'Checking weather enforcement.' : 'Weather enforcement is unavailable. Activate to retry.'
  const errorMessage = error === 'write' ? 'Weather enforcement update failed.' : 'Could not read weather enforcement.'

  return (
    <div
      className={`${className} ${styles.control}`}
      data-tooltip-dismissed={tooltipDismissed}
      onPointerEnter={() => setTooltipDismissed(false)}
    >
      <span className={styles.status} role="status">
        {enabled === false && <><strong>Enforcement off</strong><span>Analysis active</span></>}
        {error && <strong>{error === 'write' ? 'Update failed' : 'Status unavailable'}</strong>}
      </span>
      <button
        type="button"
        className={styles.toggle}
        data-mode={mode}
        role={known ? 'switch' : undefined}
        aria-checked={known ? enabled : undefined}
        aria-label={known || pending ? 'Weather enforcement' : 'Retry loading weather enforcement'}
        aria-describedby={descriptionId}
        aria-disabled={pending || undefined}
        aria-busy={pending || undefined}
        onClick={pending ? undefined : toggle}
        onFocus={() => setTooltipDismissed(false)}
        onKeyDown={(event) => {
          if (event.key === 'Escape') setTooltipDismissed(true)
        }}
      >
        <span aria-hidden="true">{enabled === true ? '✓' : enabled === false ? '−' : pending ? '…' : '?'}</span>
      </button>
      <span className={styles.tooltip} id={descriptionId} role="tooltip">
        {error && <>{errorMessage}{known && ' Showing the last confirmed setting.'} </>}
        {description}
      </span>
    </div>
  )
}
