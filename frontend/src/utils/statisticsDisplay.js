const airportCalendar = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Africa/Casablanca',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

const measurement = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 })
const dateTick = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const publicationTime = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium',
  timeStyle: 'medium',
  timeZone: 'UTC',
})

export function defaultStatisticsFilters() {
  const { year, month, day } = Object.fromEntries(
    airportCalendar.formatToParts(new Date()).map(({ type, value }) => [type, value]),
  )
  const endDate = `${year}-${month}-${day}`
  // Shift the airport's calendar date by six days without applying a UTC offset to the filter.
  const start = new Date(`${endDate}T00:00:00Z`)
  start.setUTCDate(start.getUTCDate() - 6)

  return { startDate: start.toISOString().slice(0, 10), endDate, airlineId: '' }
}

export function formatStatistic(value, unit = '') {
  return Number.isFinite(value) ? `${measurement.format(value)}${unit}` : 'Unavailable'
}

export function formatStatisticsDate(value) {
  const timestamp = Date.parse(`${value}T00:00:00Z`)
  return Number.isFinite(timestamp) ? dateTick.format(timestamp) : value
}

export function formatPublicationTime(value) {
  const timestamp = Date.parse(value)
  return Number.isFinite(timestamp) ? `${publicationTime.format(timestamp)} UTC` : null
}
