# One Grid Arena — kichik Rust custom map (~50 o'yinchi)

Python generator Rust'ning `.map` (WorldSerialization: LZ4 + protobuf) faylini to'g'ridan-to'g'ri yaratadi.
Tayyor fayl: **`output/onegrid_1250.map`** (1250 m, 8x8 grid, ~0.76 km² quruqlik).

| Top-down | 3D |
|---|---|
| ![](output/01_map_topdown.png) | ![](output/02_map_3d.png) |

| Qatlamlar | Reja |
|---|---|
| ![](output/03_layers.png) | ![](output/04_layout_plan.png) |

> Rasmlar generatorning render'lari, RustEdit screenshot'lari emas.

## Xarita tarkibi
- **King Hill** (markaz, E4) — tekis tepalikli mesa, Tier2 loot, asosiy PvP / monument joyi
- **NW Rock Ridge** (B2–C2) — qoyalar, tosh/metal
- **SE Arid** — cho'l biomi (sulfur)
- **SW / NE o'rmonlar** — daraxt, uy qurish joylari
- Orol atrofida plyaj (Beach topology) — o'yinchilar spawn bo'ladi
- Ocean, Beach, Field, Forest, Cliff, Summit, Mainland, Tier0/1/2 topologiyalari, splat va biome qatlamlari to'ldirilgan

## Qayta generatsiya
```bash
pip install numpy lz4 matplotlib
python3 generator/generate.py --size 1250 --seed 50   # --size 1000 yanada kichik
python3 generator/render.py output 1250
```

## Keyingi qadamlar (RustEdit'da, Windows)
1. RustEdit'ni o'rnating (rustedit.io), `output/onegrid_1250.map` ni oching.
2. Monumentlarni qo'shing (Prefab List). Generator ularni qo'shmaydi, chunki prefab ID'lari o'yin fayllaridan olinadi.
   50 kishi uchun tavsiya: King Hill tepasiga 1 ta katta monument (masalan, Dome yoki Satellite Dish),
   2–3 ta kichik (Gas Station, Supermarket, Mining Outpost), 4–6 ta Small/Large Monument + recycler.
3. Agar xohlasangiz, yo'llarni chizing (Road tool).
4. Saqlang, xaritani yuklab bo'ladigan URL'ga joylang va serverda ishga tushiring:
   `+server.levelurl "https://.../onegrid_1250.map" +server.maxplayers 50`
