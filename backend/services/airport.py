from psycopg import Connection
from psycopg.rows import DictRow

from database import read_transaction
from errors import DataUnavailable
from models import AirportAlert, AirportOverviewResponse, AirportResponse, GateState, RadarResponse, TrackingAt
from repositories import airport as repository


def airport_geometry(connection: Connection[DictRow]) -> AirportResponse:
    row = repository.layout(connection)
    if row is None or not row["paths"].get("paths"):
        raise DataUnavailable("Published airport layout or paths unavailable")
    return AirportResponse.model_validate(row)


def airport() -> AirportResponse:
    with read_transaction() as connection:
        return airport_geometry(connection)


def radar() -> RadarResponse:
    with read_transaction() as connection:
        rows = repository.radar_aircraft(connection)
        gates = repository.gates(connection)

    # The visible-aircraft mart provides run IDs, but no run watermark or sequence.
    simulation_id = rows[0]["simulation_id"] if rows else None
    return RadarResponse(
        simulation_id=simulation_id,
        last_sequence=None,
        updated_at=max((row["timestamp"] for row in rows), default=None),
        aircraft=[TrackingAt.model_validate({key: value for key, value in row.items() if key != "simulation_id"})
                  for row in rows],
        gates=gates,
    )


def overview() -> AirportOverviewResponse:
    with read_transaction() as connection:
        row = repository.overview(connection)
        if row is None:
            raise DataUnavailable("Published airport overview unavailable")
        gates = [GateState.model_validate(gate) for gate in repository.gates(connection)]

    alerts = [
        AirportAlert(type="GATE_CONFLICT", message=f"Gate {gate.gate_id} has conflicting assignments",
                     gate_id=gate.gate_id, flight_id=None)
        for gate in gates if gate.status == "CONFLICT"
    ]
    return AirportOverviewResponse(**row, gates=gates, alerts=alerts)
