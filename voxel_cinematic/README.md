# Voxel cinematic: test shot

A hooded mage raises a glowing staff at sunset while an army gathers on the
ridge behind. All characters are original. The whole scene is built in code
with Blender (bpy): pixel-art textures, voxel terrain, characters, light,
height fog and camera DOF.

## Pipeline
1. `scene.py` builds the scene and renders it in Cycles to a linear HDR `raw.exr`.
2. `post.py` applies our own post-processing: multi-scale bloom with a
   horizontal streak, ACES tonemap, cool-shadow and warm-highlight grade,
   chromatic aberration, vignette and grain. Writes a PNG.

## Run
```
pip install bpy scipy pillow        # bpy needs Python 3.13
python scene.py --out out --res 1280x720 --samples 128
python post.py out/raw.exr renders/frame.png
```
`out/scene.blend` is saved as well, so you can open the scene in the Blender UI.

Rendering runs on the CPU: about 15 s for a 640x360 preview at 24 samples, 3 min for 1280x720 at 128 samples. Use a PC with a
GPU for animation.
