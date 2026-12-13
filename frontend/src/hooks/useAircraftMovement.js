import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { indexAirportPaths, interpolatePathMovement, planPathMovement } from '../utils/pathInterpolation.js'

const maxAnimationMs = 1000

function sameTarget(a, b) {
  return a.x === b.x && a.y === b.y && a.heading_deg === b.heading_deg
    && a.path_id === b.path_id && a.path_variant === b.path_variant
    && a.path_distance === b.path_distance && a.gate_id === b.gate_id
}

function updateTrack(target, previous, geometry, now) {
  if (previous && sameTarget(previous.target, target)) {
    return { ...previous, target }
  }

  const path = previous && planPathMovement(previous.pose, target, geometry)
  if (!path) {
    return { target, pose: target, movement: null }
  }

  const elapsed = Date.parse(target.timestamp) - Date.parse(previous.target.timestamp)
  const duration = elapsed > 0 ? Math.min(elapsed, maxAnimationMs) : maxAnimationMs

  return { target, pose: previous.pose, movement: { path, startedAt: now, duration } }
}

export function useAircraftMovement(aircraft, airportReference) {
  const geometry = useMemo(() => indexAirportPaths(airportReference), [airportReference])
  const lastTracks = useRef(null)
  const [poses, setPoses] = useState(() => new Map(aircraft.map((target) => [target.aircraft_id, target])))

  useLayoutEffect(() => {
    const previousTracks = lastTracks.current
    const now = performance.now()
    const tracks = new Map(aircraft.map((target) => [
      target.aircraft_id,
      updateTrack(target, previousTracks?.get(target.aircraft_id), geometry, now),
    ]))
    lastTracks.current = tracks

    let frameId = requestAnimationFrame(animate)

    function animate(time) {
      const poses = new Map()
      let moving = false

      for (const [aircraftId, track] of tracks) {
        if (track.movement) {
          const { path, startedAt, duration } = track.movement
          const progress = (time - startedAt) / duration

          if (progress >= 1) {
            track.pose = track.target
            track.movement = null
          } else {
            if (progress > 0) {
              track.pose = interpolatePathMovement(path, progress)
            }
            moving = true
          }
        }

        poses.set(aircraftId, track.pose)
      }

      setPoses(poses)
      if (moving) {
        frameId = requestAnimationFrame(animate)
      }
    }

    return () => cancelAnimationFrame(frameId)
  }, [aircraft, geometry])

  return poses
}
