const geometryTolerance = 0.01

function pathKey(pathId, variant) {
  return `${pathId}:${variant}`
}

function routeLeg(path, fromIndex, toIndex) {
  const start = path?.waypoints?.[fromIndex]
  const end = path?.waypoints?.[toIndex]

  if (!start || !end || fromIndex >= toIndex || start.distance >= end.distance) {
    return null
  }

  return { path, fromIndex, toIndex, start, end }
}

export function indexAirportPaths({ layout, paths }) {
  const pathsByKey = new Map(paths.paths.map((path) => [pathKey(path.path_id, path.variant), path]))
  const routesByGate = new Map((layout.route_templates ?? []).map(({ gate_id, arrival, departure }) => [
    gate_id,
    [...arrival, ...departure].map(({ path_id, variant, from_index, to_index }) => (
      routeLeg(pathsByKey.get(pathKey(path_id, variant)), from_index, to_index)
    )),
  ]))

  return { pathsByKey, routesByGate }
}

function matchingPosition(a, b) {
  return Math.abs(a.x - b.x) <= geometryTolerance && Math.abs(a.y - b.y) <= geometryTolerance
}

function findLegs(fromPath, toPath, route) {
  if (route) {
    const fromIndex = route.findIndex((leg) => leg?.path === fromPath)
    const toIndex = route.findIndex((leg) => leg?.path === toPath)

    return fromIndex >= 0 && toIndex >= fromIndex ? route.slice(fromIndex, toIndex + 1) : null
  }

  return fromPath === toPath && fromPath.waypoints
    ? [routeLeg(fromPath, 0, fromPath.waypoints.length - 1)]
    : null
}

function distanceOnLeg(leg, distance) {
  return Number.isFinite(distance)
    && distance >= leg.start.distance - geometryTolerance
    && distance <= leg.end.distance + geometryTolerance
}

function sampleLeg(leg, distance) {
  const { waypoints, path_id, variant } = leg.path
  let low = leg.fromIndex
  let high = leg.toIndex

  while (low + 1 < high) {
    const middle = Math.floor((low + high) / 2)
    if (waypoints[middle].distance <= distance) {
      low = middle
    } else {
      high = middle
    }
  }

  const a = waypoints[low]
  const b = waypoints[high]
  const dx = b.x - a.x
  const dy = b.y - a.y
  const span = b.distance - a.distance
  const fraction = span > 0 ? (distance - a.distance) / span : 0
  // Heading is clockwise from north in the map's downward-positive Y axis.
  const heading = Math.atan2(dx, -dy) * 180 / Math.PI

  return {
    x: a.x + dx * fraction,
    y: a.y + dy * fraction,
    heading_deg: (heading + 360) % 360,
    path_id,
    path_variant: variant,
    path_distance: distance,
  }
}

export function planPathMovement(from, to, { pathsByKey, routesByGate }) {
  if (from.gate_id && to.gate_id && from.gate_id !== to.gate_id) {
    return null
  }

  const fromPath = pathsByKey.get(pathKey(from.path_id, from.path_variant))
  const toPath = pathsByKey.get(pathKey(to.path_id, to.path_variant))
  if (!fromPath || !toPath) {
    return null
  }

  const gateId = to.gate_id ?? from.gate_id
  const legs = findLegs(fromPath, toPath, routesByGate.get(gateId))
  if (!legs || !legs.every((leg, index) => leg && (index === 0 || matchingPosition(legs[index - 1].end, leg.start)))) {
    return null
  }

  const first = legs[0]
  const last = legs.at(-1)
  if (!distanceOnLeg(first, from.path_distance) || !distanceOnLeg(last, to.path_distance)) {
    return null
  }

  const start = Math.max(first.start.distance, Math.min(first.end.distance, from.path_distance))
  const end = Math.max(last.start.distance, Math.min(last.end.distance, to.path_distance))
  if ((first === last && end < start)
    || !matchingPosition(from, sampleLeg(first, start))
    || !matchingPosition(to, sampleLeg(last, end))) {
    return null
  }

  // Bound each leg by the selected gate's route, including joins inside shared taxiways.
  const spans = legs.map((leg, index) => {
    const fromDistance = index === 0 ? start : leg.start.distance
    const toDistance = leg === last ? end : leg.end.distance

    return { leg, fromDistance, length: toDistance - fromDistance }
  }).filter(({ length }) => length > 0)

  const length = spans.reduce((total, span) => total + span.length, 0)
  return length > 0 ? { spans, length, gateId } : null
}

export function interpolatePathMovement({ spans, length, gateId }, progress) {
  let remaining = progress * length
  let index = 0

  while (index < spans.length - 1 && remaining >= spans[index].length) {
    remaining -= spans[index].length
    index += 1
  }

  const { leg, fromDistance, length: spanLength } = spans[index]
  const position = sampleLeg(leg, fromDistance + Math.min(remaining, spanLength))
  return { ...position, gate_id: gateId }
}
