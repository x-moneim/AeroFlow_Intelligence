export function formatFlightLabel(value) {
  if (!value) {
    return null
  }

  const text = value.toLowerCase().replaceAll('_', ' ')
  return text[0].toUpperCase() + text.slice(1)
}
