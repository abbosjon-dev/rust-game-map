"""Generate a small "one grid" style Rust custom map for ~50 players.

Usage:  python3 generator/generate.py [--size 1250] [--seed 50] [--out output]

Produces:
    output/onegrid_<size>.map   – loadable in RustEdit / a Rust server (levelurl)
    output/*.png                – preview renders (top-down map, 3D, layers)
"""
import argparse
import os

import numpy as np

import rustmap

# ---- Rust enums ----
SPLAT = dict(dirt=0, snow=1, sand=2, rock=3, grass=4, forest=5, stones=6, gravel=7)
BIOME = dict(arid=0, temperate=1, tundra=2, arctic=3)
T = dict(Field=1, Cliff=2, Summit=4, Beachside=8, Beach=16, Forest=32, Forestside=64,
         Ocean=128, Oceanside=256, Decor=512, Monument=1024, Road=2048, Roadside=4096,
         Swamp=8192, River=16384, Riverside=32768, Lake=65536, Lakeside=131072,
         Offshore=262144, Rail=524288, Railside=1048576, Building=2097152,
         Cliffside=4194304, Mountain=8388608, Clutter=16777216, Alt=33554432,
         Tier0=67108864, Tier1=134217728, Tier2=268435456, Mainland=536870912,
         Hilltop=1073741824)

HEIGHT_RES = 1025   # heightmap / water map resolution
SPLAT_RES = 1024    # splat / biome / alpha / topology resolution


# ---------------- noise utilities ----------------
def box_blur(a, r):
    if r < 1:
        return a
    for axis in (0, 1):
        p = np.pad(a, [(r + 1, r) if ax == axis else (0, 0) for ax in (0, 1)], mode="edge")
        c = np.cumsum(p, axis=axis)
        if axis == 0:
            a = (c[2 * r + 1:] - c[:-2 * r - 1]) / (2 * r + 1)
        else:
            a = (c[:, 2 * r + 1:] - c[:, :-2 * r - 1]) / (2 * r + 1)
    return a


def blur(a, r):
    for _ in range(3):  # 3 box blurs ~ gaussian
        a = box_blur(a, r)
    return a


def value_noise(rng, n, cells):
    g = rng.random((cells + 3, cells + 3))
    t = np.linspace(0, cells, n, endpoint=False) + 1
    i = t.astype(int)
    f = t - i
    f = f * f * (3 - 2 * f)
    a = g[np.ix_(i, i)] * (1 - f)[None, :] + g[np.ix_(i, i + 1)] * f[None, :]
    b = g[np.ix_(i + 1, i)] * (1 - f)[None, :] + g[np.ix_(i + 1, i + 1)] * f[None, :]
    return a * (1 - f)[:, None] + b * f[:, None]


def fbm(rng, n, base=4, octaves=5, gain=0.5):
    out, amp, tot = np.zeros((n, n)), 1.0, 0.0
    for o in range(octaves):
        out += amp * value_noise(rng, n, base * 2 ** o)
        tot += amp
        amp *= gain
    return out / tot


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------- terrain design ----------------
def build_heights(size, seed):
    """Returns heights in metres on HEIGHT_RES grid, indexed [z, x] (z=0 is south)."""
    rng = np.random.default_rng(seed)
    n = HEIGHT_RES
    c = np.linspace(-1, 1, n)
    X, Z = np.meshgrid(c, c)            # X east, Z north
    r = np.sqrt(X ** 2 + Z ** 2)
    ang = np.arctan2(Z, X)

    # Island outline: wobbly circle (radius ~0.72 of half-size) -> ocean ring for edge
    wobble = 0.06 * np.sin(3 * ang + 1.3) + 0.04 * np.sin(5 * ang + 0.4)
    wobble += 0.10 * (fbm(rng, n, base=3, octaves=4) - 0.5)
    coast = 0.78 + wobble
    land = smoothstep(coast + 0.02, coast - 0.10, r)          # 0 ocean .. 1 inland

    rolling = fbm(rng, n, base=4, octaves=6)
    detail = fbm(rng, n, base=16, octaves=3)

    h = -28 + 28 * smoothstep(coast + 0.18, coast, r)          # ocean shelf
    h += land * (4 + 22 * rolling + 4 * detail)                # rolling land

    # Central "King Hill" – contested PvP zone in the middle of the map
    # (flat-topped mesa so there is room for a monument / fight area on top)
    rk = np.sqrt(X ** 2 + Z ** 2)
    hill = smoothstep(0.24, 0.09, rk)
    h = h * (1 - 0.7 * hill) + land * 30 * hill

    # North-west rocky ridge (cliffs, stone/metal ore)
    ridge_d = np.abs((X + 0.45) * 0.6 + (Z - 0.40) * 0.8)
    along = np.exp(-(((X + 0.45) * 0.8 - (Z - 0.40) * 0.6) / 0.22) ** 2)
    h += land * 34 * np.exp(-(ridge_d / 0.07) ** 2) * along * (0.6 + 0.8 * detail)

    # South-east dunes (arid side)
    h += land * 5 * (detail - 0.5) * smoothstep(0.2, 0.6, X - Z)

    # Gentle beaches: compress heights near sea level
    near = (h > -1.5) & (h < 6)
    h = np.where(near, h * 0.6, h)
    return blur(h, 2), X, Z, r, coast


def to_splat_grid(a):
    return 0.25 * (a[:-1, :-1] + a[1:, :-1] + a[:-1, 1:] + a[1:, 1:])


def build_layers(h, size, seed, X, Z):
    rng = np.random.default_rng(seed + 1)
    n = SPLAT_RES
    hs = to_splat_grid(h)
    Xs, Zs = to_splat_grid(X), to_splat_grid(Z)
    cell = size / n
    gz, gx = np.gradient(hs, cell)
    slope = np.degrees(np.arctan(np.hypot(gx, gz)))
    rd = np.sqrt(Xs ** 2 + Zs ** 2)

    ocean = hs < 0.0
    land = ~ocean
    beach = land & (hs < 3.0)
    near_ocean = blur(ocean.astype(float), 6) > 0.01
    beach |= land & near_ocean & (hs < 4.5) & (slope < 15)

    forest_noise = fbm(rng, n, base=6, octaves=4)
    forest = land & ~beach & (forest_noise > 0.47) & (slope < 32) & (hs > 4)
    # keep the King Hill top open (fight zone) with sparse trees only on its flanks
    forest &= rd > 0.12
    forestside = (blur(forest.astype(float), 4) > 0.05) & ~forest & land

    cliff = land & (slope > 38)
    cliffside = (blur(cliff.astype(float), 3) > 0.05) & ~cliff & land
    summit = land & (hs > 0.85 * hs.max())
    mountain = land & (hs > 0.65 * hs.max())
    edge = Xs - Zs + 0.35 * (fbm(rng, n, base=5, octaves=4) - 0.5)
    arid = land & (edge > 0.45)

    # ---- topology ----
    top = np.zeros((n, n), dtype=np.int64)
    def add(mask, *names):
        for nm in names:
            top[mask] |= T[nm]
    add(ocean, "Ocean")
    add(ocean & (hs < -15), "Offshore")
    add(ocean & near_ocean & (hs > -6), "Oceanside")
    add(land, "Mainland")
    add(beach, "Beach")
    add(land & ~beach & (blur(beach.astype(float), 4) > 0.05), "Beachside")
    add(land & ~beach & ~forest & ~cliff, "Field")
    add(forest, "Forest")
    add(forestside, "Forestside")
    add(cliff, "Cliff")
    add(cliffside, "Cliffside")
    add(summit, "Summit", "Hilltop")
    add(mountain, "Mountain")
    add(land & ~beach & ~cliff, "Clutter", "Decor")
    # loot tiers: outer ring Tier0, middle Tier1, King Hill Tier2
    add(rd >= 0.45, "Tier0")
    add((rd < 0.45) & (rd >= 0.18), "Tier1")
    add(rd < 0.18, "Tier2")

    # ---- splat (weights sum to 255) ----
    w = np.zeros((8, n, n))
    w[SPLAT["sand"]] = ocean * 1.0 + beach * 1.0
    w[SPLAT["grass"]] = (land & ~beach & ~forest & ~cliff) * (0.75 + 0.25 * forest_noise)
    w[SPLAT["dirt"]] = (land & ~beach) * 0.15 + forestside * 0.25
    w[SPLAT["forest"]] = forest * 0.9
    w[SPLAT["rock"]] = cliff * 1.0 + cliffside * 0.4
    w[SPLAT["stones"]] = summit * 0.5
    w[SPLAT["gravel"]] = mountain * 0.2
    w[SPLAT["sand"]] += arid * 0.6
    w = np.stack([blur(c, 1) for c in w])
    w /= np.maximum(w.sum(0, keepdims=True), 1e-6)
    splat = np.round(w * 255).astype(np.uint8)

    # ---- biome ----
    b = np.zeros((4, n, n))
    arid_w = smoothstep(0.35, 0.55, edge)
    b[BIOME["arid"]] = arid_w
    b[BIOME["temperate"]] = 1 - arid_w
    biome = np.round(b * 255).astype(np.uint8)

    alpha = np.full((n, n), 255, dtype=np.uint8)
    info = dict(ocean=ocean, beach=beach, forest=forest, cliff=cliff, summit=summit,
                arid=arid, slope=slope, hs=hs, rd=rd)
    return splat, biome, alpha, top.astype(np.int32), info


def height_to_short(h):
    """Rust terrain: height 1000 m, offset -500 m; stored as Float2Short(norm)."""
    norm = np.clip((h + 500.0) / 1000.0, 0, 1)
    return np.round(norm * 32767).astype("<i2")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, default=1250)
    ap.add_argument("--seed", type=int, default=50)
    ap.add_argument("--out", default="output")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    h, X, Z, r, coast = build_heights(a.size, a.seed)
    splat, biome, alpha, topo, info = build_layers(h, a.size, a.seed, X, Z)

    heights = height_to_short(h)
    water = np.full_like(heights, height_to_short(np.array(0.0)))   # sea level 0 m
    maps = {
        "terrain": heights.tobytes(),
        "height": heights.tobytes(),
        "splat": splat.astype(np.uint8).tobytes(),
        "biome": biome.tobytes(),
        "alpha": alpha.tobytes(),
        "topology": topo.astype("<i4").tobytes(),
        "water": water.astype("<i2").tobytes(),
    }
    path = os.path.join(a.out, f"onegrid_{a.size}.map")
    rustmap.save(path, a.size, maps)
    np.savez_compressed(os.path.join(a.out, "_layers.npz"), h=h, splat=splat, biome=biome,
                        topo=topo, **{k: v for k, v in info.items()})

    land = ~info["ocean"]
    land_km2 = land.mean() * (a.size / 1000) ** 2
    print(f"wrote {path}  ({os.path.getsize(path)/1e6:.1f} MB)")
    print(f"size {a.size} m, land {land_km2:.2f} km^2, height {h.min():.1f}..{h.max():.1f} m")
    for k in ("beach", "forest", "cliff", "summit", "arid"):
        print(f"  {k:7s} {100*info[k][land].mean():5.1f}% of land")


if __name__ == "__main__":
    main()
