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

## Run in Blender on your PC (Eevee, GPU)
Nothing to install: Blender ships with bpy and numpy. In a terminal, from this folder:
```
blender -b -P scene.py -- --engine eevee --samples 64 --out out
blender -b -P post.py -- out/raw.exr out/frame.png
```
On Windows, `blender` is usually `"C:\Program Files\Blender Foundation\Blender 4.x\blender.exe"`
(use your own version number).

Cycles on the GPU: `--engine cycles --gpu --samples 128`.
To change the scene by hand, open `out/scene.blend` in Blender.

## Run without Blender (Python bpy module, Cycles on the CPU)
```
pip install bpy                     # bpy needs Python 3.13
python scene.py --out out --res 1280x720 --samples 128
python post.py out/raw.exr renders/frame.png
```
`out/scene.blend` is saved as well, so you can open the scene in the Blender UI.

Rendering runs on the CPU: about 15 s for a 640x360 preview at 24 samples, 3 min for 1280x720 at 128 samples. Eevee needs a GPU.
