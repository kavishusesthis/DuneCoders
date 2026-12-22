import json
import random
from pathlib import Path

# Grid dimensions (50 x 50 = 2,500 cells)
GRID_WIDTH = 50
GRID_HEIGHT = 50
TOTAL_CELLS = GRID_WIDTH * GRID_HEIGHT

# Target coverage lowered to ~52% so zones have plenty of open desert between them
TARGET_ZONE_COVERAGE = 0.52
TARGET_ZONE_CELLS = int(TOTAL_CELLS * TARGET_ZONE_COVERAGE)  # ~1,300 cells (~130 per zone)

# Minimum empty desert cells between any two different zones (and between BASE and zones)
ZONE_BUFFER = 2
MIN_SEED_DIST = 10.0

# Real-world geomorphological terrain types (strictly the 5 requested)
FAVOURABLE_TERRAIN = {
    "hamada": {"move_cost": 1.0, "elev_range": (0.65, 0.90)},  # Rocky desert plateau
    "reg": {"move_cost": 1.2, "elev_range": (0.45, 0.65)},     # Gravel plain
    "wadi": {"move_cost": 1.4, "elev_range": (0.20, 0.40)},    # Dry riverbed / valley
}

UNFAVOURABLE_TERRAIN = {
    "playa": {"move_cost": 2.5, "elev_range": (0.05, 0.20)},   # Dry salt/mud flat
    "erg": {"move_cost": 3.5, "elev_range": (0.40, 0.85)},     # Shifting sand-dune sea
}

ALL_TERRAIN = {**FAVOURABLE_TERRAIN, **UNFAVOURABLE_TERRAIN}

# Operational Base kept separate from the 10 main zones (no fav% rule or stats)
BASE_SPEC = ("BASE", "Arrakeen Command", "operational_base", 4, 4)  # 4x4 = 16 cells

# Strictly the 10 main zones (5 Settlements + 5 Extraction Zones)
# Format: (zone_id, name, zone_type, target_fav_ratio)
ZONE_DEFS = [
    # 5 Settlements (S1 - S5)
    ("S1", "Habbanya Erg", "settlement", 0.78),
    ("S2", "The Great Flat", "settlement", 0.76),
    ("S3", "The Minor Erg", "settlement", 0.75),
    ("S4", "The Funeral Plain", "settlement", 0.80),
    ("S5", "Imperial Basin", "settlement", 0.77),

    # 5 Extraction Zones (E1 - E5)
    ("E1", "Habbanya Ridge", "extraction", 0.75),
    ("E2", "Broken Land", "extraction", 0.74),
    ("E3", "Hagga Basin", "extraction", 0.76),
    ("E4", "Plastic Basin", "extraction", 0.78),
    ("E5", "Cielago Depression", "extraction", 0.75),
]


def pick_terrain(rng: random.Random, favourable_prob: float) -> tuple[str, dict, bool]:
    """Randomly select one of the 5 terrain types based on favourable probability."""
    if rng.random() < favourable_prob:
        terrain_name = rng.choice(list(FAVOURABLE_TERRAIN.keys()))
        return terrain_name, FAVOURABLE_TERRAIN[terrain_name], True
    else:
        terrain_name = rng.choice(list(UNFAVOURABLE_TERRAIN.keys()))
        return terrain_name, UNFAVOURABLE_TERRAIN[terrain_name], False


def can_claim_cell(
    x: int,
    y: int,
    zid: str,
    owner_map: dict[tuple[int, int], str],
    buffer: int = ZONE_BUFFER,
) -> bool:
    """Return True if (x, y) is free and at least `buffer` cells away from every other zone/BASE."""
    if (x, y) in owner_map:
        return False
    for dy in range(-buffer, buffer + 1):
        for dx in range(-buffer, buffer + 1):
            other = owner_map.get((x + dx, y + dy))
            if other is not None and other != zid:
                return False
    return True


def place_random_seed_points(
    rng: random.Random,
    count: int,
    owner_map: dict[tuple[int, int], str],
    min_dist: float = MIN_SEED_DIST,
) -> list[tuple[int, int]]:
    """Force all 4 corners first, then scatter the remaining seeds across the grid."""
    # Always place these 4 corners FIRST so no corner (like top-right) can ever be empty
    corner_sectors = [
        (38, 45, 38, 45),  # top-right corner (guaranteed)
        (4, 11, 38, 45),   # top-left corner
        (4, 11, 4, 11),    # bottom-left corner
        (38, 45, 4, 11),   # bottom-right corner
    ]

    # Remaining 6 sectors for the middle & edges
    other_sectors = [
        (20, 30, 38, 45),  # top-center
        (20, 30, 4, 11),   # bottom-center
        (4, 12, 20, 30),   # mid-left
        (38, 45, 20, 30),  # mid-right
        (15, 25, 24, 34),  # upper-mid interior
        (26, 35, 16, 26),  # lower-mid interior
    ]
    rng.shuffle(other_sectors)

    ordered_sectors = corner_sectors + other_sectors
    points: list[tuple[int, int]] = []

    for x_min, x_max, y_min, y_max in ordered_sectors:
        if len(points) >= count:
            break
        placed = False
        for _ in range(500):
            x = rng.randint(x_min, x_max)
            y = rng.randint(y_min, y_max)
            if not can_claim_cell(x, y, "__SEED__", owner_map, buffer=ZONE_BUFFER):
                continue
            if all(((x - px) ** 2 + (y - py) ** 2) ** 0.5 >= min_dist for px, py in points):
                points.append((x, y))
                placed = True
                break
        if not placed:
            for _ in range(300):
                x = rng.randint(x_min, x_max)
                y = rng.randint(y_min, y_max)
                if can_claim_cell(x, y, "__SEED__", owner_map, buffer=ZONE_BUFFER) and (x, y) not in points:
                    points.append((x, y))
                    break

    # Final fallback if any point is still missing
    while len(points) < count:
        x = rng.randint(4, GRID_WIDTH - 5)
        y = rng.randint(4, GRID_HEIGHT - 5)
        if can_claim_cell(x, y, "__SEED__", owner_map, buffer=ZONE_BUFFER) and (x, y) not in points:
            points.append((x, y))

    return points


def stamp_base_randomly(
    rng: random.Random,
    grid_matrix: list[list[dict]],
    owner_map: dict[tuple[int, int], str],
) -> dict:
    """Place the 4x4 Operational Base at a random interior location (no fav% stats)."""
    region_id, name, region_type, w, h = BASE_SPEC
    x_start = rng.randint(15, GRID_WIDTH - w - 15)
    y_start = rng.randint(15, GRID_HEIGHT - h - 15)

    cells = []
    elevations = []

    for y in range(y_start, y_start + h):
        for x in range(x_start, x_start + w):
            terrain_name = "hamada"
            props = FAVOURABLE_TERRAIN[terrain_name]
            elevation = round(rng.uniform(*props["elev_range"]), 3)

            grid_matrix[y][x].update({
                "terrain": terrain_name,
                "elevation": elevation,
                "move_cost": props["move_cost"],
                "zone_id": region_id,
                "zone_type": region_type,
            })
            owner_map[(x, y)] = region_id
            cells.append([x, y])
            elevations.append(elevation)

    total_cells = len(cells)
    avg_elev = round(sum(elevations) / total_cells, 3)
    elev_var = round(sum((e - avg_elev) ** 2 for e in elevations) / total_cells, 4)

    return {
        "name": name,
        "type": region_type,
        "anchor": cells[0],
        "area_cells": total_cells,
        "avg_elevation": avg_elev,
        "elevation_variance": elev_var,
        "cells": cells,
    }


def grow_random_zones(
    rng: random.Random,
    grid_matrix: list[list[dict]],
    owner_map: dict[tuple[int, int], str],
) -> dict:
    """Scatter 10 zone seeds across all corners & sectors and grow separated organic shapes."""
    seed_points = place_random_seed_points(rng, len(ZONE_DEFS), owner_map, min_dist=MIN_SEED_DIST)

    zone_cells_map: dict[str, list[tuple[int, int]]] = {}
    frontiers: dict[str, list[tuple[int, int]]] = {}

    for (zone_id, _, _, _), (sx, sy) in zip(ZONE_DEFS, seed_points):
        zone_cells_map[zone_id] = [(sx, sy)]
        owner_map[(sx, sy)] = zone_id
        frontiers[zone_id] = [
            (sx + dx, sy + dy)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
            if 0 <= sx + dx < GRID_WIDTH and 0 <= sy + dy < GRID_HEIGHT
        ]

    # Grow zones organically while enforcing ZONE_BUFFER separation
    total_claimed = len(ZONE_DEFS)
    zone_ids = [z[0] for z in ZONE_DEFS]

    while total_claimed < TARGET_ZONE_CELLS:
        active_ids = [zid for zid in zone_ids if frontiers[zid]]
        if not active_ids:
            break
        zid = min(active_ids, key=lambda k: len(zone_cells_map[k]) + rng.uniform(0, 12))

        cand_idx = rng.randrange(len(frontiers[zid]))
        cx, cy = frontiers[zid].pop(cand_idx)

        if not can_claim_cell(cx, cy, zid, owner_map, buffer=ZONE_BUFFER):
            continue

        owner_map[(cx, cy)] = zid
        zone_cells_map[zid].append((cx, cy))
        total_claimed += 1

        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < GRID_WIDTH and 0 <= ny < GRID_HEIGHT and (nx, ny) not in owner_map:
                frontiers[zid].append((nx, ny))

    # Assign terrain (>70% favourable) and build zone metadata index
    index = {}
    for zone_id, name, zone_type, fav_ratio in ZONE_DEFS:
        raw_coords = sorted(zone_cells_map[zone_id])
        zone_cells = []
        favourable_cells = []
        unfavourable_cells = []

        for cx, cy in raw_coords:
            terrain_name, props, is_fav = pick_terrain(rng, favourable_prob=fav_ratio)
            elevation = round(rng.uniform(*props["elev_range"]), 3)

            grid_matrix[cy][cx].update({
                "terrain": terrain_name,
                "elevation": elevation,
                "move_cost": props["move_cost"],
                "zone_id": zone_id,
                "zone_type": zone_type,
            })

            coord = [cx, cy]
            zone_cells.append(coord)
            if is_fav:
                favourable_cells.append(coord)
            else:
                unfavourable_cells.append(coord)

        total_cells = len(zone_cells)
        # Strictly enforce > 70% favourable terrain
        min_fav_needed = int(total_cells * 0.70) + 1
        while len(favourable_cells) < min_fav_needed and unfavourable_cells:
            coord = unfavourable_cells.pop(rng.randrange(len(unfavourable_cells)))
            cx, cy = coord
            new_terrain = rng.choice(list(FAVOURABLE_TERRAIN.keys()))
            new_props = FAVOURABLE_TERRAIN[new_terrain]
            grid_matrix[cy][cx].update({
                "terrain": new_terrain,
                "elevation": round(rng.uniform(*new_props["elev_range"]), 3),
                "move_cost": new_props["move_cost"],
            })
            favourable_cells.append(coord)

        # Place anchor at the favourable cell closest to the zone's true center (centroid)
        cx_avg = sum(c[0] for c in zone_cells) / total_cells
        cy_avg = sum(c[1] for c in zone_cells) / total_cells
        anchor = min(
            favourable_cells,
            key=lambda c: (c[0] - cx_avg) ** 2 + (c[1] - cy_avg) ** 2,
        )

        elevations = [grid_matrix[cy][cx]["elevation"] for cx, cy in zone_cells]
        fav_pct = round(len(favourable_cells) / total_cells, 3)
        avg_elev = round(sum(elevations) / total_cells, 3)
        elev_var = round(sum((e - avg_elev) ** 2 for e in elevations) / total_cells, 4)

        index[zone_id] = {
            "name": name,
            "type": zone_type,
            "anchor": anchor,
            "area_cells": total_cells,
            "favourable_terrain_pct": fav_pct,
            "unfavourable_terrain_pct": round(1.0 - fav_pct, 3),
            "avg_elevation": avg_elev,
            "elevation_variance": elev_var,
            "cells": zone_cells,
            "favourable_cells": favourable_cells,
            "unfavourable_cells": unfavourable_cells,
        }

    return index


def generate_single_grid(seed: int = 999) -> dict:
    """Generate a single 50x50 Arrakis master grid with evenly scattered, separated zones."""
    rng = random.Random(seed)

    # 1. Create the blank 50x50 open desert canvas
    grid_matrix = [[None for _ in range(GRID_WIDTH)] for _ in range(GRID_HEIGHT)]
    for y in range(GRID_HEIGHT):
        for x in range(GRID_WIDTH):
            terrain_name, props, _ = pick_terrain(rng, favourable_prob=0.35)
            elevation = round(rng.uniform(*props["elev_range"]), 3)
            grid_matrix[y][x] = {
                "x": x,
                "y": y,
                "terrain": terrain_name,
                "elevation": elevation,
                "move_cost": props["move_cost"],
                "zone_id": None,
                "zone_type": None,
            }

    # 2. Place BASE in the interior and grow the 10 separated organic zones across all corners & sectors
    owner_map: dict[tuple[int, int], str] = {}
    facilities_index = {"BASE": stamp_base_randomly(rng, grid_matrix, owner_map)}
    zones_index = grow_random_zones(rng, grid_matrix, owner_map)

    # 3. Flatten 2D matrix into a list of 2,500 cell objects for easy JSON export
    flat_grid = [grid_matrix[y][x] for y in range(GRID_HEIGHT) for x in range(GRID_WIDTH)]

    return {
        "metadata": {
            "width": GRID_WIDTH,
            "height": GRID_HEIGHT,
            "total_cells": TOTAL_CELLS,
            "seed": seed,
            "terrain_types": list(ALL_TERRAIN.keys()),
        },
        "facilities": facilities_index,
        "zones": zones_index,
        "grid": flat_grid,
    }


def save_grid(grid_data: dict, output_path: Path) -> None:
    """Save the generated grid dictionary as a formatted JSON file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(grid_data, f, indent=2)


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parents[2]
    output_file = repo_root / "data" / "raw" / "hero_grid.json"

    hero_grid = generate_single_grid(seed=999)
    save_grid(hero_grid, output_file)

    total_zone_cells = sum(z["area_cells"] for z in hero_grid["zones"].values())
    total_base_cells = sum(f["area_cells"] for f in hero_grid["facilities"].values())
    empty_cells = TOTAL_CELLS - total_zone_cells - total_base_cells

    print(f"Saved 50x50 Hero Grid to: {output_file}")
    print(f"Terrain types: {', '.join(hero_grid['metadata']['terrain_types'])}")
    print(
        f"Total cells: {TOTAL_CELLS} | Zones: {total_zone_cells} ({total_zone_cells/TOTAL_CELLS*100:.1f}%) | "
        f"BASE: {total_base_cells} | Empty desert: {empty_cells}\n"
    )

    for group in (hero_grid["facilities"], hero_grid["zones"]):
        for zid, info in group.items():
            print(f"Zone ID    : {zid}")
            print(f"Zone Name  : {info['name']}")
            print(f"Zone Type  : {info['type']}")
            print(f"Anchor Cell: {info['anchor']}")
            print(f"Cells ({info['area_cells']}): {info['cells']}")
            print("-" * 80)