"""Map the V2 waypoint edges to exclusive movement blocks."""

from bisect import bisect_left, bisect_right
from itertools import pairwise


# Pad edges on either side of a block boundary to leave room for the aircraft.
CLEARANCE = 40.0
JUNCTION_CLEARANCE = 2 * CLEARANCE


def _arrival_blocks(path, start, end):
    threshold = path["waypoints"][path["segment_end_indices"][1]]["distance"]
    blocks = []
    if start < threshold + CLEARANCE:
        blocks.append("ARRIVAL_APPROACH")
    if end > threshold - CLEARANCE:
        blocks.append("RWY_ARR")
    if end > path["length"] - JUNCTION_CLEARANCE:
        blocks.append("ARRIVAL_TAXI")
    return tuple(blocks)


def _departure_blocks(path, start, end):
    threshold = path["waypoints"][path["segment_end_indices"][-2]]["distance"]
    blocks = []
    if start < JUNCTION_CLEARANCE:
        blocks.append("DEPARTURE_TAXI")
    if start < threshold + CLEARANCE:
        blocks.append("RWY_DEP")
    if end > threshold - CLEARANCE:
        blocks.append("DEPARTURE_EXIT")
    return tuple(blocks)


def _taxi_blocks(path, first, last, boundaries, zones, spine_y):
    path_resources = path["resources"]
    blocks = []
    if path["path_type"] == "GATE":
        blocks.extend(resource for resource in path_resources if resource != "APRON_SPINE")
    if blocks and min(first["y"], last["y"]) >= spine_y + JUNCTION_CLEARANCE:
        return tuple(blocks)

    # All traffic in the shared apron travels west, including the gate merges.
    west = bisect_left(boundaries, min(first["x"], last["x"]) - CLEARANCE)
    east = bisect_right(boundaries, max(first["x"], last["x"]) + CLEARANCE)
    blocks.extend(zones[west:east + 1])
    if "ARRIVAL_TAXI" in path_resources and first["distance"] < JUNCTION_CLEARANCE:
        blocks.append("RWY_ARR")
    if "DEPARTURE_TAXI" in path_resources and last["distance"] > path["length"] - JUNCTION_CLEARANCE:
        blocks.append("RWY_DEP")
    return tuple(blocks)


def build_movement_blocks(paths, gates, routes):
    gates_by_x = sorted(gates.values(), key=lambda gate: gate["x"])
    gate_x = [gate["x"] for gate in gates_by_x]
    boundaries = (
        gate_x[0] - (gate_x[1] - gate_x[0]) / 2,
        *((west + east) / 2 for west, east in pairwise(gate_x)),
        gate_x[-1] + (gate_x[-1] - gate_x[-2]) / 2,
    )
    zones = (
        "DEPARTURE_TAXI",
        *(f"APRON_{gate['gate_id']}" for gate in gates_by_x),
        "ARRIVAL_TAXI",
    )
    gate_entry = routes[gates_by_x[0]["gate_id"]]["arrival"][-1]
    entry_path = paths[gate_entry["path_id"], gate_entry["variant"]]
    spine_y = entry_path["waypoints"][gate_entry["from_index"]]["y"]

    result = {}
    for key, path in paths.items():
        resources = path["resources"]
        edges = pairwise(path["waypoints"])
        if "RWY_ARR" in resources:
            blocks = (_arrival_blocks(path, start["distance"], end["distance"]) for start, end in edges)
        elif "RWY_DEP" in resources:
            blocks = (_departure_blocks(path, start["distance"], end["distance"]) for start, end in edges)
        elif "APRON_SPINE" in resources:
            blocks = (_taxi_blocks(path, start, end, boundaries, zones, spine_y) for start, end in edges)
        else:
            blocks = (tuple(resources) for _ in edges)
        result[key] = tuple(blocks)
    return result
