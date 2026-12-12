import { useEffect, useState } from 'react'
import { fetchAirportReference } from '../../api/airport.js'
import AircraftLayer from '../../components/AircraftLayer/AircraftLayer.jsx'
import AirportMap from '../../components/AirportMap/AirportMap.jsx'
import FlightDetails from '../../components/FlightDetails/FlightDetails.jsx'
import FlightTrackLayer from '../../components/FlightTrackLayer/FlightTrackLayer.jsx'
import { GateStatusLayer, GateStatusSummary } from '../../components/GateStatus/GateStatus.jsx'
import RadarIndicators from '../../components/RadarIndicators/RadarIndicators.jsx'
import { useFlightDetails } from '../../hooks/useFlightDetails.js'
import { useLiveRadar } from '../../hooks/useLiveRadar.js'
import styles from './LiveRadar.module.css'

const messages = {
  loading: 'Loading airport map…',
  unavailable: 'Airport reference data is currently unavailable.',
  error: 'Could not load the airport map.',
}

export default function LiveRadar() {
  const [request, setRequest] = useState({ status: 'loading' })
  const {
    snapshot, streamId, connection, initialRequestFailed, selectedAircraftId, selectAircraft,
  } = useLiveRadar()
  const selectedAircraft = snapshot?.aircraft.find(({ aircraft_id }) => aircraft_id === selectedAircraftId)
  const { details, track } = useFlightDetails(selectedAircraft?.aircraft_id, selectedAircraft?.flight_id)
  const layout = request.data?.layout
  const gateStates = new Map(snapshot?.gates.map(({ gate_id, status }) => [gate_id, status]))
  const gates = (layout?.gates ?? snapshot?.gates ?? []).map(({ gate_id, x, y }) => ({
    gate_id,
    x,
    y,
    status: gateStates.get(gate_id),
  }))

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller

    fetchAirportReference(signal)
      .then((data) => {
        if (!signal.aborted) {
          setRequest(data ? { status: 'ready', data } : { status: 'unavailable' })
        }
      })
      .catch(() => {
        if (!signal.aborted) {
          setRequest({ status: 'error' })
        }
      })

    return () => controller.abort()
  }, [])

  return (
    <>
      <h1 className={styles.heading}>Live Radar</h1>
      <div className={styles.operations}>
        <RadarIndicators snapshot={snapshot} connection={connection} initialRequestFailed={initialRequestFailed} />
        <GateStatusSummary gates={gates} />
      </div>
      {request.status === 'ready' ? (
        <div className={styles.workspace} data-has-selection={Boolean(selectedAircraft)}>
          <AirportMap layout={layout}>
            <GateStatusLayer gates={gates} />
            {selectedAircraft && track.data && <FlightTrackLayer track={track.data} />}
            {snapshot && (
              <AircraftLayer
                key={`${streamId}:${snapshot.simulation_id}`}
                aircraft={snapshot.aircraft}
                airportReference={request.data}
                selectedAircraftId={selectedAircraftId}
                onSelect={selectAircraft}
              />
            )}
          </AirportMap>
          {selectedAircraft && (
            <FlightDetails
              aircraft={selectedAircraft}
              details={details}
              track={track}
              onClose={() => selectAircraft(null)}
            />
          )}
        </div>
      ) : (
        <p className={styles.message} role={request.status === 'error' ? 'alert' : 'status'}>
          {messages[request.status]}
        </p>
      )}
    </>
  )
}
