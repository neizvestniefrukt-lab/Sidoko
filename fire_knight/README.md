# Fire knight

Horned voxel knight with lava showing through cracks in dark armour: the
opponent of the frost mage. Same scale, texel size and rig, so poses fit both.

| File | What it is |
|---|---|
| `fire_knight.blend` | Character with studio light |
| `fire_knight.glb` | Rigged model in the rest pose for game engines (no bevels, edge glow or halo) |
| `fire_knight_atlas.png` | Pixel-art texture |
| `renders/` | Rendered views |

- **Rig** `KnightRig`: same bones as `MageRig`. The sword is weighted to `hand.R`.
- **Glow**: materials `Knight_Lava`, `Knight_Eyes` and `Knight_Edge`, bloom in the compositor.

## Rebuild
```
pip install bpy && python build.py --render
```
`build.py` imports `../frost_mage/build.py`. `--scale 60 --samples 20 --out DIR`
gives a quick preview.
