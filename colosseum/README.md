# Voxel colosseum

Round arena with seating tiers, two gatehouses, a hall behind the open gate,
fire bowls, banners and a surrounding village. Built in code by `build.py`.

`colosseum.blend` has three scenes that share one model:

| Scene | Light | Cameras |
|---|---|---|
| `Day` | warm sun, blue sky, voxel clouds | hero, stands, banner_row, gate, arena, brazier, tunnel |
| `Dusk` | blue evening, fire stands out | aerial, top |
| `Sunset` | red sky, square sun, ground mist | sunset |

Collections: `Architecture`, `Banners_Flags`, `Fire_Lights`, `Surroundings`.
Repeated parts are linked duplicates: edit one bay and all copies change.
1 unit = 1 m. Glow, haze and sun rays are in the compositor.

```
blender -b -P build.py -- --render                                # Blender 5.x
python build.py --render --only hero --scale 50 --samples 16      # pip install bpy
```
Shot names for `--only` are the camera names in the table. Without `--render`
only the `.blend` is written.
