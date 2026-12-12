export const flightStatuses = {
  SCHEDULED: 'Scheduled',
  IN_PROGRESS: 'In progress',
  COMPLETED: 'Completed',
  CANCELLED: 'Cancelled',
}

const number = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 3 })
const utcDateTime = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'UTC',
})

export function formatOverviewNumber(value) {
  return Number.isFinite(value) ? number.format(value) : null
}

export function formatOverviewTime(value) {
  const timestamp = Date.parse(value)
  return Number.isFinite(timestamp) ? utcDateTime.format(timestamp) : null
}
