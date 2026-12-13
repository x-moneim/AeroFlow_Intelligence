import { useId, useState } from 'react'
import styles from './StatisticsFilters.module.css'

export default function StatisticsFilters({ initialFilters, airlines, onApply }) {
  const [draft, setDraft] = useState(initialFilters)
  const airlineListId = useId()
  const rangeInvalid = Boolean(draft.startDate && draft.endDate && draft.startDate > draft.endDate)

  function apply(event) {
    event.preventDefault()
    if (!rangeInvalid) {
      onApply({ ...draft, airlineId: draft.airlineId.trim() })
    }
  }

  return (
    <form className={styles.panel} aria-label="Statistics filters" onSubmit={apply}>
      <div className={styles.controls}>
        <label>
          Start date
          <input
            type="date"
            required
            value={draft.startDate}
            onChange={(event) => setDraft({ ...draft, startDate: event.target.value })}
          />
        </label>
        <label>
          End date
          <input
            type="date"
            required
            value={draft.endDate}
            onChange={(event) => setDraft({ ...draft, endDate: event.target.value })}
          />
        </label>
        <label>
          Airline ID
          <input
            type="text"
            placeholder="All airlines"
            list={airlines.length > 0 ? airlineListId : undefined}
            value={draft.airlineId}
            onChange={(event) => setDraft({ ...draft, airlineId: event.target.value })}
          />
        </label>
        {airlines.length > 0 && (
          <datalist id={airlineListId}>
            {airlines.map(({ airline_id, airline_name }) => (
              <option key={airline_id} value={airline_id} label={airline_name} />
            ))}
          </datalist>
        )}
        <button type="submit" disabled={rangeInvalid}>Apply filters</button>
      </div>
      <p className={styles.note}>Airport-local dates. Both dates are included.</p>
      {rangeInvalid && <p className={styles.error} role="status">End date must be on or after the start date.</p>}
    </form>
  )
}
