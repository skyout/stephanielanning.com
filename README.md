# stephanielanning.com

Website for stephanielanning.com: an interactive 3D Christmas card. A snowy house in Maine at twilight, built in Blender, shown with [Three.js](https://threejs.org), and finished with a brushstroke filter so it looks hand-painted.

![The card: a snow-covered house with glowing windows under the words Merry Christmas](public/preview.jpg)

## Run it on your computer

You need [Node.js](https://nodejs.org) 22.12 or newer.

```sh
npm install
npm run dev
```

Open the address it prints (usually http://localhost:5173). The page reloads by itself when you save a file.

| Command | What it does |
| --- | --- |
| `npm run dev` | Starts a local server for working on the site |
| `npm run build` | Writes the finished site to `dist/` |
| `npm run preview` | Serves `dist/` locally, to check a build before uploading it |

## Where things are

| Path | What it is |
| --- | --- |
| `index.html` | The page: canvas, hint text and speaker button |
| `src/main.js` | Scene, camera, controls, loading and animation |
| `src/paint-pass.js` | The hand-painted brushstroke filter |
| `src/snowfall.js` | Falling snow |
| `src/music.js` | Background music and the speaker button |
| `src/assets/` | The 3D model (`.glb`) and the music (`.mp3`) |
| `public/` | Icons, link-preview image and server settings, copied into the build as they are |
| `scene/` | Python scripts that build the 3D model and the music |

To change the house or the music, see [scene/README.md](scene/README.md). You can also replace `src/assets/christmas-house.glb` with your own export.

Add `?paint=0` to the address to see the scene without the brushstroke filter.

## Put it on GoDaddy

This needs GoDaddy **Web Hosting** with cPanel. The drag-and-drop Website Builder can't host custom files.

1. Run `npm run build`.
2. In GoDaddy, open **My Products > Web Hosting > Manage > cPanel Admin > File Manager** and go to `public_html`, or to this domain's own folder if it is an extra domain on the plan.
3. In **Settings**, tick **Show Hidden Files**, so you can see `.htaccess`.
4. Upload everything **inside** `dist/`, including `.htaccess`. `index.html` should sit directly in `public_html`.

Once the SSL certificate is active, remove the `#` from the last three lines of `public/.htaccess`, then build and upload again. That sends every visitor to `https://`.

## Music

"Silent Night" (Franz Xaver Gruber, 1818, public domain), in an instrumental arrangement synthesized for this card. It uses no samples or recordings by anyone else.

Browsers don't allow sound until a visitor interacts with a page, so the music usually starts on the first tap, drag or key press.

## License

[MIT](LICENSE). The font in `scene/fonts/` has its own license, the [SIL Open Font License](scene/fonts/OFL.txt).
