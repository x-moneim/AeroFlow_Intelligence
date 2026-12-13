import { useId, useState } from 'react'
import { useAirportOverview, useOverviewFlights } from '../../hooks/useAirportOverview.js'
import AirportKpis from './components/AirportKpis.jsx'
import FlightFilters from './components/FlightFilters.jsx'
import FlightTable from './components/FlightTable.jsx'
import OperationalAlerts from './components/OperationalAlerts.jsx'
import OverviewGates from './components/OverviewGates.jsx'
import styles from './AirportOverview.module.css'

const directions = [
  { value: 'ARRIVAL', label: 'Arrivals' },
  { value: 'DEPARTURE', label: 'Departures' },
]

export default function AirportOverview() {
  const overview = useAirportOverview()
  const [direction, setDirection] = useState(directions[0].value)
  const [filters, setFilters] = useState({ date: null, airlineId: '', status: '' })
  const tabsId = useId()
  const airportDate = overview.data?.date
  const date = filters.date ?? airportDate ?? ''
  const flights = useOverviewFlights({
    ...filters,
    date,
    direction,
    enabled: filters.date !== null || overview.status !== 'loading',
  })

  function navigateTabs(event) {
    let next
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      next = directions.find(({ value }) => value !== direction).value
    } else if (event.key === 'Home') {
      next = directions[0].value
    } else if (event.key === 'End') {
      next = directions[1].value
    } else {
      return
    }

    event.preventDefault()
    setDirection(next)
    document.getElementById(`${tabsId}-${next}-tab`)?.focus()
  }

  return (
    <>
      <h1 className={styles.heading}>Airport Overview</h1>
      <div className={styles.dashboard}>
        <AirportKpis overview={overview} />
        <div className={styles.operations}>
          <OverviewGates gates={overview.data?.gates} loading={overview.status === 'loading'} />
          <OperationalAlerts alerts={overview.data?.alerts} loading={overview.status === 'loading'} />
        </div>

        <section className={styles.board} aria-label="Airport flights">
          <div className={styles.boardHeading}>
            <h2>Flights</h2>
            <div className={styles.tabs} role="tablist" aria-label="Flight direction" onKeyDown={navigateTabs}>
              {directions.map(({ value, label }) => (
                <button
                  type="button"
                  role="tab"
                  key={value}
                  id={`${tabsId}-${value}-tab`}
                  aria-selected={direction === value}
                  aria-controls={`${tabsId}-${value}-panel`}
                  tabIndex={direction === value ? 0 : -1}
                  onClick={() => setDirection(value)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          <FlightFilters airportDate={airportDate} onApply={setFilters} />
          {directions.map(({ value, label }) => (
            <div
              key={value}
              role="tabpanel"
              id={`${tabsId}-${value}-panel`}
              aria-labelledby={`${tabsId}-${value}-tab`}
              hidden={direction !== value}
            >
              {direction === value && <FlightTable result={flights} directionLabel={label} date={date} />}
            </div>
          ))}
        </section>
      </div>
    </>
  )
}
