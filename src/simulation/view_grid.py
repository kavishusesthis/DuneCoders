import json
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

repo_root = Path(__file__).resolve().parents[2]
grid_file = repo_root / "data" / "raw" / "hero_grid.json"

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

# Marker colors for facilities and zones (W1/W2 removed)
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

ax.set_title(f"Arrakis Pulse — 50×50 Master Grid (seed={data['metadata']['seed']})")
ax.set_xlabel("X coordinate")
ax.set_ylabel("Y coordinate")

# Legend for the 5 terrain types
legend_handles = [mpatches.Patch(color=c, label=t) for t, c in TERRAIN_COLORS.items()]
ax.legend(handles=legend_handles, bbox_to_anchor=(1.02, 1), loc="upper left", title="Terrain")

plt.tight_layout()
plt.show()