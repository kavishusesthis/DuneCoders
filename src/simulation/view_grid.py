import json
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.lines import Line2D

repo_root = Path(__file__).resolve().parents[2]
grid_file = repo_root / "data" / "raw" / "hero_grid.json"
sensors_file = repo_root / "data" / "raw" / "sandworm_sensors.json"

with open(grid_file, "r", encoding="utf-8") as f:
    data = json.load(f)

width = data["metadata"]["width"]
height = data["metadata"]["height"]

# Color map for the 5 geomorphological terrain types
TERRAIN_COLORS = {
    # Favourable
    "hamada": "#8c7b6b",   # Rocky desert plateau
    "reg": "#c2b280",      # Gravel plain
    "wadi": "#6e9f75",     # Dry riverbed / valley
    # Unfavourable
    "playa": "#d4c391",    # Dry salt/mud flat
    "erg": "#d9822b",      # Shifting sand-dune sea
}

# Build RGB grid image
rgb_grid = [[None for _ in range(width)] for _ in range(height)]
for cell in data["grid"]:
    hex_color = TERRAIN_COLORS[cell["terrain"]].lstrip("#")
    rgb = tuple(int(hex_color[i:i+2], 16) / 255.0 for i in (0, 2, 4))
    rgb_grid[cell["y"]][cell["x"]] = rgb

fig, ax = plt.subplots(figsize=(10, 10))
ax.imshow(rgb_grid, origin="lower")

# Marker colors for facilities and zones
REGION_COLORS = {
    "operational_base": "cyan",
    "settlement": "lime",
    "extraction": "red",
}

for group in (data.get("facilities", {}), data["zones"]):
    for zid, info in group.items():
        ax_x, ax_y = info["anchor"]
        color = REGION_COLORS.get(info["type"], "white")
        ax.scatter(ax_x, ax_y, color=color, s=80, edgecolors="black", zorder=5)
        ax.text(
            ax_x + 0.6,
            ax_y + 0.6,
            zid,
            color="white",
            fontsize=8,
            fontweight="bold",
            bbox=dict(facecolor="black", alpha=0.6, pad=1.5),
        )

# Overlay sandworm vibration sensors
sensors_loaded = False
if sensors_file.exists():
    with open(sensors_file, "r", encoding="utf-8") as f:
        sensors = json.load(f)
    sensors_loaded = bool(sensors)
    for s in sensors:
        ax.scatter(
            s["x"],
            s["y"],
            color="yellow",
            marker="^",
            s=90,
            edgecolors="black",
            zorder=6,
        )
        ax.text(
            s["x"] - 1.2,
            s["y"] - 1.8,
            s["sensor_id"],
            color="yellow",
            fontsize=7,
            fontweight="bold",
            bbox=dict(facecolor="black", alpha=0.6, pad=1.0),
        )

ax.set_title(f"Arrakis Pulse — 50×50 Master Grid (seed={data['metadata']['seed']})")
ax.set_xlabel("X coordinate (col)")
ax.set_ylabel("Y coordinate (row)")

# Legend for the 5 terrain types + sensors
legend_handles = [mpatches.Patch(color=c, label=t) for t, c in TERRAIN_COLORS.items()]
if sensors_loaded:
    legend_handles.append(
        Line2D(
            [0],
            [0],
            marker="^",
            color="w",
            label="vibration sensor",
            markerfacecolor="yellow",
            markeredgecolor="black",
            markersize=9,
        )
    )

ax.legend(handles=legend_handles, bbox_to_anchor=(1.02, 1), loc="upper left", title="Terrain / Sensors")

plt.tight_layout()
plt.show()