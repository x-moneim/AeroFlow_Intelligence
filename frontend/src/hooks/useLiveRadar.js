import { useEffect, useState } from 'react'
import { fetchRadarSnapshot, openRadarSocket, readRadarMessage } from '../api/radar.js'

const reconnectDelayMs = 2000

function replaceSnapshot(current, snapshot, streamId) {
  const keepSelection = current.selectedAircraftId !== null
    && current.snapshot?.simulation_id === snapshot.simulation_id
    && snapshot.aircraft.some(({ aircraft_id }) => aircraft_id === current.selectedAircraftId)

  return { snapshot, streamId, selectedAircraftId: keepSelection ? current.selectedAircraftId : null }
}

export function useLiveRadar() {
  const [radar, setRadar] = useState({ snapshot: null, streamId: null, selectedAircraftId: null })
  const [connection, setConnection] = useState('connecting')
  const [initialRequestFailed, setInitialRequestFailed] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    let socket
    let connectionTimer
    let receivedLiveSnapshot = false
    let connectionCount = 0

    fetchRadarSnapshot(signal)
      .then((initialSnapshot) => {
        if (!signal.aborted && !receivedLiveSnapshot) {
          setRadar((current) => replaceSnapshot(current, initialSnapshot, null))
        }
      })
      .catch(() => {
        if (!signal.aborted && !receivedLiveSnapshot) {
          setInitialRequestFailed(true)
        }
      })

    function reconnect() {
      setConnection('reconnecting')
      connectionTimer = window.setTimeout(connect, reconnectDelayMs)
    }

    function connect() {
      try {
        socket = openRadarSocket()
      } catch {
        reconnect()
        return
      }

      const currentStream = ++connectionCount
      socket.onopen = () => setConnection('connected')
      socket.onmessage = ({ data }) => {
        let nextSnapshot
        try {
          nextSnapshot = readRadarMessage(data)
        } catch {
          return
        }

        // Live snapshots win even when the server supplies no sequence or timestamp.
        receivedLiveSnapshot = true
        setRadar((current) => replaceSnapshot(current, nextSnapshot, currentStream))
      }
      socket.onclose = reconnect
    }

    // Let effect cleanup cancel the initial connection before opening a socket.
    connectionTimer = window.setTimeout(connect, 0)

    return () => {
      controller.abort()
      window.clearTimeout(connectionTimer)

      if (socket) {
        socket.onopen = null
        socket.onmessage = null
        socket.onclose = null
        socket.close()
      }
    }
  }, [])

  function selectAircraft(aircraftId) {
    setRadar((current) => {
      if (aircraftId === current.selectedAircraftId) {
        return current
      }

      if (aircraftId !== null && (current.snapshot?.simulation_id !== radar.snapshot?.simulation_id
        || !current.snapshot?.aircraft.some(({ aircraft_id }) => aircraft_id === aircraftId))) {
        return current
      }

      return { ...current, selectedAircraftId: aircraftId }
    })
  }

  return { ...radar, connection, initialRequestFailed, selectAircraft }
}
