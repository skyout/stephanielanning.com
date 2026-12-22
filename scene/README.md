# Building the scene

Scripts that make the 3D model and the music in `src/assets/`. You only need them to change the house or the tune; the website builds without them.

| File | What it makes |
| --- | --- |
| `make_textures.py` | Image textures: brick, snow, sky, window glow and so on |
| `build_house.py` | The whole Blender scene, saved as `.blend` and exported as `.glb` |
| `compose_music.py` | The "Silent Night" loop |

Results go to `scene/textures/` and `scene/out/`, which git ignores.

## Set up

You need Python 3.13, because the `bpy` package (Blender as a Python module) is tied to that version. The music also needs [ffmpeg](https://ffmpeg.org). Run everything from the main project folder:

```sh
python -m venv .venv
.venv\Scripts\activate          # Windows; on Mac or Linux: source .venv/bin/activate
pip install -r scene/requirements.txt
```

## Rebuild the model

```sh
python scene/make_textures.py
python scene/build_house.py -- --export
npx @gltf-transform/cli meshopt scene/out/christmas-house.glb src/assets/christmas-house.glb --level medium
```

The last step compresses the model from about 29 MB to 9 MB and puts it in the website. Run `npm run dev` to see it.

You can also run the second step with an installed copy of Blender 5.3:

```sh
blender --background --python scene/build_house.py -- --export
```

The options are listed at the top of `build_house.py`. For example, `--render 1` saves a preview picture.

## Rebuild the music

```sh
python scene/compose_music.py src/assets/silent-night.mp3
```

## Good to know

- `src/main.js` looks for three material names: `TwilightSky`, `SoftWhiteLetters` and anything starting with `Bulb_`. If you rename them in `build_house.py`, change them in `src/main.js` too.
- Editing the `.blend` by hand works, but running `build_house.py` again overwrites it. Save your version somewhere else.
- The lettering uses Playfair Display, under the SIL Open Font License in `fonts/OFL.txt`.
