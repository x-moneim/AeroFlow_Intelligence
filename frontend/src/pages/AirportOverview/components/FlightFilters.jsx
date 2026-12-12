import { useState } from 'react'
import { flightStatuses } from '../../../utils/airportOverviewDisplay.js'
import styles from './FlightFilters.module.css'

export default function FlightFilters({ airportDate, onApply }) {
  const [date, setDate] = useState(null)
  const [airlineId, setAirlineId] = useState('')
  const [status, setStatus] = useState('')

  function apply(event) {
    event.preventDefault()
    onApply({ date, airlineId: airlineId.trim(), status })
  }

  return (
    <form className={styles.filters} onSubmit={apply} aria-label="Flight filters">
      <label>
        Airport-local date
        <input type="date" value={date ?? airportDate ?? ''} onChange={(event) => setDate(event.target.value)} />
      </label>
      <label>
        Airline ID
        <input
          type="text"
          placeholder="All airlines"
          value={airlineId}
          onChange={(event) => setAirlineId(event.target.value)}
        />
      </label>
      <label>
        Flight status
        <select value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">All statuses</option>
          {Object.entries(flightStatuses).map(([value, label]) => (
            <option value={value} key={value}>{label}</option>
          ))}
        </select>
      </label>
      <button type="submit">Apply filters</button>
    </form>
  )
}
