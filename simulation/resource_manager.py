"""Atomic gate reservations and V2 path resource locks."""


class ResourceManager:
    def __init__(self, gate_ids) -> None:
        self.gates: dict[str, str | None] = {gate_id: None for gate_id in gate_ids}
        self.occupied: set[str] = set()
        self.locks: dict[str, str] = {}

    def reserve_gate(self, aircraft_id: str) -> str | None:
        for gate_id, owner in self.gates.items():
            if owner is None:
                self.gates[gate_id] = aircraft_id
                return gate_id
        return None

    def occupy_gate(self, gate_id: str, aircraft_id: str) -> None:
        if self.gates[gate_id] != aircraft_id:
            raise ValueError("gate is not reserved by this aircraft")
        self.occupied.add(gate_id)

    def release_gate(self, gate_id: str, aircraft_id: str) -> None:
        if self.gates[gate_id] != aircraft_id:
            raise ValueError("gate is not owned by this aircraft")
        self.occupied.discard(gate_id)
        self.gates[gate_id] = None

    def transfer(self, aircraft_id: str, resources: list[str]) -> bool:
        wanted = set(resources)
        if any(self.locks.get(resource) not in (None, aircraft_id) for resource in wanted):
            return False
        for resource, owner in list(self.locks.items()):
            if owner == aircraft_id and resource not in wanted:
                del self.locks[resource]
        for resource in wanted:
            self.locks[resource] = aircraft_id
        return True

    def release_movement(self, aircraft_id: str) -> None:
        self.transfer(aircraft_id, [])
