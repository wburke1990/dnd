# Nila pilot loader (draft Owlbear Rodeo extension)

Draft only: nothing here has been installed, built or run. It is the phase 2
starting point for the Owlbear trial; see `docs/vtt-trial-owlbear-report.md`.

## What it does

- **Load scene from bundle.** Reads `../out/pilot-bundle.json` (written by
  `uv --directory scripts run python -m vtt.owlbear.bundle`), sets the grid
  type and scale and fog, and adds the scene's map and tokens to the open
  scene. Images come from the GM's Owlbear uploads, matched by file name. Tokens
  with no image become circles.
- **Roll initiative / Next turn.** Rolls d20 plus each token's
  `initiativeMod`; the satyrs share one roll, as the run sheet says. The result
  goes in item metadata under `nila.dnd.pilot/initiative`, and a copy under
  Owlbear's own Initiative Tracker key.
- **Run one scripted round.** Steps through every turn: each satyr moves two
  cells toward the first PC, takes 6 HP off that PC, and moves back.
- **Take party to another scene / Place party.** The SDK cannot switch scenes,
  so the party's tokens are kept in room metadata while the GM opens the other
  scene by hand.
- **Accept commands from local service** (`src/bridge.js`). Opens a WebSocket to
  `ws://127.0.0.1:8765` and runs `move`, `setHp` and `next` commands sent by an
  agent.

## Phase 2: install and test

Each step marked *approval* is in the report's approval list.

1. *Approval:* create an Owlbear Rodeo account (free Nestling tier is enough
   for the pilot: 200 MB storage, 2 rooms).
2. Upload `maps/Brauron.jpg`, `maps/Hunt_Battlefield_I.webp` and
   `characters/portraits/pax-verdant.png` to Owlbear by hand, keeping the file
   names. Create two scenes from the two maps.
3. *Approval:* `npm install` in this folder (adds `@owlbear-rodeo/sdk` and
   `vite` from npm), then `npm run dev`. Vite serves on localhost only.
4. In Owlbear: Profile → Add Extension → `http://localhost:5173/manifest.json`.
   If Owlbear refuses a plain-http URL, *approval:* host the built folder on an
   https static host (GitHub Pages or similar), which makes it public.
5. In the room, open the extension, pick the bundle file, choose a scene, press
   **Load scene from bundle**. Check that the map and 6 or 16 tokens appear,
   and that each satyr's metadata shows HP 31, AC 14, initiative +3.
6. Press **Roll initiative**, then **Run one scripted round**. Install
   Owlbear's Initiative Tracker and check that it shows the same order.
7. Bridge test. *Approval:* run a local WebSocket service on
   `127.0.0.1:8765` (no port open to the internet). Tick the bridge box; allow
   Chrome's local network access prompt if it appears; send one `move`, one
   `setHp` and one `next`. If the browser blocks it, record that, and decide
   whether to try a hosted `wss://` relay (*approval*, internet-facing).
8. Measure with a second computer joined as a player: load time of the scene
   with 24 tokens and with 30, frame rate while panning (browser dev tools
   FPS meter), and 20 rolls of Owlbear's Dice extension in a few seconds.

## Known unknowns

- The exported builder names (`buildImage`, `buildShape`) and the
  `downloadImages` return shape are taken from the SDK source; confirm them
  against the installed SDK version.
- The map grid sizes in the bundle are guesses (25 px per cell on Brauron, 64
  on the battlemap). Set them with Owlbear's grid tool and copy the values back
  into `bundle.py`.
