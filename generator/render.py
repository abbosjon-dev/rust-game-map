"""Preview renders of the generated map (top-down, 3D, layers, zone plan)."""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LightSource

OUT = sys.argv[1] if len(sys.argv) > 1 else "output"
SIZE = int(sys.argv[2]) if len(sys.argv) > 2 else 1250
d = np.load(os.path.join(OUT, "_layers.npz"))
hs, ocean, beach, forest, cliff, summit, arid = (d[k] for k in
    ("hs", "ocean", "beach", "forest", "cliff", "summit", "arid"))
n = hs.shape[0]


def colour_map():
    img = np.zeros((n, n, 3))
    depth = np.clip(-hs / 28, 0, 1)[..., None]
    img[:] = np.array([0.35, 0.62, 0.70]) * (1 - depth) + np.array([0.10, 0.25, 0.42]) * depth
    land = ~ocean
    img[land] = [0.47, 0.58, 0.30]
    img[land & arid] = [0.72, 0.64, 0.42]
    img[forest] = [0.22, 0.38, 0.20]
    img[forest & arid] = [0.42, 0.45, 0.25]
    img[beach] = [0.86, 0.80, 0.60]
    img[summit] = [0.55, 0.55, 0.50]
    img[cliff] = [0.42, 0.40, 0.38]
    ls = LightSource(azdeg=315, altdeg=40)
    shade = ls.hillshade(hs, vert_exag=3, dx=SIZE / n, dy=SIZE / n)
    img[land] = img[land] * (0.55 + 0.6 * shade[land, None])
    return np.clip(img, 0, 1)


def grid(ax):
    cells = int(SIZE // 146.3)
    step = SIZE / cells
    for i in range(1, cells):
        ax.axvline(i * step, color="k", lw=0.5, alpha=0.35)
        ax.axhline(i * step, color="k", lw=0.5, alpha=0.35)
    for cx in range(cells):
        for cz in range(cells):
            ax.text(cx * step + 5, SIZE - cz * step - 5, f"{chr(65+cx)}{cz}",
                    fontsize=6, va="top", color="k", alpha=0.6)
    return cells


def top_down():
    fig, ax = plt.subplots(figsize=(10, 10), dpi=110)
    # [z, x] with z=0 south -> origin lower so north is up
    ax.imshow(colour_map(), origin="lower", extent=[0, SIZE, 0, SIZE])
    cells = grid(ax)
    ax.set_title(f"One Grid Arena – {SIZE}m map ({cells}x{cells} grid) – top-down render")
    ax.set_xticks([]); ax.set_yticks([])
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "01_map_topdown.png")); plt.close(fig)


def three_d():
    s = 4
    hh = hs[::s, ::s]
    img = colour_map()[::s, ::s]
    x = np.linspace(0, SIZE, hh.shape[1])
    X, Z = np.meshgrid(x, x)
    fig = plt.figure(figsize=(12, 8), dpi=110)
    ax = fig.add_subplot(projection="3d")
    ax.plot_surface(X, Z, np.maximum(hh, -2), facecolors=img, rstride=1, cstride=1,
                    linewidth=0, antialiased=False, shade=False)
    ax.set_box_aspect((1, 1, 0.18)); ax.view_init(elev=38, azim=-60); ax.set_axis_off()
    ax.set_title("3D view from the south-east (height x3 for readability)")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "02_map_3d.png")); plt.close(fig)


def layers():
    topo = d["topo"]
    fig, axs = plt.subplots(2, 2, figsize=(11, 11), dpi=100)
    a = axs[0, 0]; im = a.imshow(hs, origin="lower", cmap="terrain", vmin=-30, vmax=70)
    fig.colorbar(im, ax=a, fraction=0.046, label="m"); a.set_title("Heightmap")
    a = axs[0, 1]; a.imshow(d["splat"][[4, 5, 2]].transpose(1, 2, 0), origin="lower")
    a.set_title("Splat (R=grass, G=forest, B=sand)")
    a = axs[1, 0]
    t = np.zeros((n, n, 3))
    for bit, col in [(128, (0.2, .4, .8)), (16, (.95, .9, .6)), (1, (.5, .75, .4)),
                     (32, (.1, .45, .15)), (2, (.4, .3, .3)), (4, (.8, .8, .8))]:
        t[(topo & bit) != 0] = col
    a.imshow(t, origin="lower"); a.set_title("Topology (Ocean/Beach/Field/Forest/Cliff/Summit)")
    a = axs[1, 1]
    tier = np.where(topo & (1 << 28), 2, np.where(topo & (1 << 27), 1, 0)).astype(float)
    tier[ocean] = np.nan
    a.imshow(tier, origin="lower", cmap="YlOrRd"); a.set_title("Loot tiers (Tier0 / Tier1 / Tier2)")
    for a in axs.flat:
        a.set_xticks([]); a.set_yticks([])
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "03_layers.png")); plt.close(fig)


def plan():
    fig, ax = plt.subplots(figsize=(10, 10), dpi=110)
    ax.imshow(colour_map() * 0.75 + 0.25, origin="lower", extent=[0, SIZE, 0, SIZE])
    grid(ax)
    c = SIZE / 2
    notes = [
        (c, c, "KING HILL\nTier2 loot, open top\n(main PvP / monument slot)"),
        (c - 0.22 * SIZE, c + 0.2 * SIZE, "NW ROCK RIDGE\ncliffs, stone & metal"),
        (c + 0.22 * SIZE, c - 0.2 * SIZE, "SE ARID DUNES\nsulfur / desert"),
        (c - 0.2 * SIZE, c - 0.22 * SIZE, "SW FORESTS\nwood, bases"),
        (c + 0.2 * SIZE, c + 0.22 * SIZE, "NE FORESTS\nwood, bases"),
    ]
    for x, z, txt in notes:
        ax.text(x, z, txt, ha="center", va="center", fontsize=9, weight="bold",
                bbox=dict(boxstyle="round", fc="white", alpha=0.8))
    for ang in np.linspace(0, 2 * np.pi, 8, endpoint=False):
        ax.annotate("spawn", (c + 0.36 * SIZE * np.cos(ang), c + 0.36 * SIZE * np.sin(ang)),
                    ha="center", fontsize=7, color="darkblue")
    ax.set_title("Layout plan for ~50 players (beach spawns around the island)")
    ax.set_xticks([]); ax.set_yticks([])
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "04_layout_plan.png")); plt.close(fig)


top_down(); three_d(); layers(); plan()
print("renders written to", OUT)
