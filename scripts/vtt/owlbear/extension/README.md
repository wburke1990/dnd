# Nila pilot loader (Owlbear Rodeo trial extension)

The phase 2 extension for the Owlbear trial; see `docs/vtt-trial-owlbear-report.md`.
It loaded in Will's Owlbear room in Brave on 12/29, and the agent bridge connected.

## What it does

- **Popover** (`index.html`, `src/main.js`): buttons for the GM. Load a scene
  from `../out/pilot-bundle.json`, roll initiative, next turn, run one scripted
  round, carry the party to another scene. A log panel shows what the agent did.
- **Background page** (`background.html`, `src/background.js`): Owlbear keeps it
  loaded while the room is open, so the agent can drive the room with the
  popover closed.
- **Agent bridge** (`src/bridge.js`, `agent-plugin.js`): the Vite dev server is
  the command service. An agent on this Mac sends `POST /agent/cmd`; the dev
  server passes it to the extension over Vite's own WebSocket and returns the
  extension's reply. `GET /agent/state` returns the tokens (name, id, position,
  HP) and the initiative order the extension last reported. Nothing listens
  beyond 127.0.0.1, and requests carrying a browser `Origin` header are refused.

Commands: `list`, `move` (`dx`/`dy` or `x`/`y`), `setHp` (`hp`, and `maxHp` if it changes), `next`, `initiative`,
`setInitiative` (`id` and `count`: puts a count rolled some other way on one token),
`players` (who else is in the room), `assign` (`id` and `player`: makes that player the
token's owner; it limits them only if the room's Character permission is Owner Only),
`sheet` (`name`: one character's sheet as the player sees it), `addActions` (`name` and `actions`:
adds the attacks and spells the sheet lacks; `"replace": true` also swaps those with the same name),
`loadBundle` (places the satyr scene from the bundle; `"pick": true` opens
Owlbear's image picker, `"replace": true` first clears every token the extension placed;
`"fitGrid": true` resizes the map to the bundle's grid) and
`roll` (the dev server rolls, for example `"2d6+3"` or `"2d20kh1+5"`; the
extension shows the result as a label in the scene and a notification). Items
can be named instead of given by id: `{"id": "Satyr 1"}`.

From the repo:

```
uv --directory /Users/wcb/personal/dnd/scripts run python -m vtt.owlbear.agent_cli state
uv --directory /Users/wcb/personal/dnd/scripts run python -m vtt.owlbear.agent_cli loadBundle
uv --directory /Users/wcb/personal/dnd/scripts run python -m vtt.owlbear.agent_cli roll '{"expr": "1d20+5", "label": "Satyr 1 shortbow", "near": "Satyr 1"}'
```

`loadBundle` reads the bundle file as it is on disk. After the run sheet
changes, rebuild it with `uv --directory /Users/wcb/personal/dnd/scripts run
python -m vtt.owlbear.bundle`.

How images are matched: the SDK cannot list the GM's uploads without opening
the picker. So `loadBundle` keeps the map already in the scene (a scene created
from `Hunt_Battlefield_I` has it) and places the tokens relative to it, reuses
any image already in the scene with the same file name, and draws everything
else as a labelled circle (hounds twice as wide as their riders). The satyrs and
hounds have no images in the bundle, so they are circles.

## The character sheet

A second extension in the same folder, for players as well as the GM. Its manifest is
`http://localhost:5173/sheet-manifest.json`, added the same way as the loader.

- `sheet.html`, `src/sheet.js`: the panel. `src/rules.js` holds the modifiers and dice,
  with tests in `rules.test.mjs`. `src/sheet-store.js` makes the Owlbear calls.
- `src/sheets.json`: the starting numbers. `bundle.py` also reads HP, AC and initiative from
  it. An edited sheet is stored in the room's metadata and wins over this file; "Undo all
  edits to this sheet" in the edit form deletes it.
- A player picks a character once and their browser remembers it. The extension's
  background page in the GM's browser then makes them the owner of that token, so the GM
  has to be in the room. If two players pick the same character, its current owner keeps it.
- Rolls go to everyone on the `nila.dnd.pilot/sheet-roll` channel. `state` lists the last 30
  under `sheetRolls`. After the players have rolled initiative, send
  `initiative '{"monstersOnly": true}'` to leave their rolls as they are.
- The public copy is at `https://wburke1990.github.io/dnd/sheet-manifest.json`, and that is
  the address in Will's Owlbear account. `.github/workflows/character-sheet.yml` builds it
  with `npm run build:sheet` and publishes it on each push to `main` that changes this
  folder. The pilot loader and the agent bridge are left out of that build.
- The `localhost` address is for trying a change before pushing it. Only the GM's browser
  on this Mac can load it.

## Steps for the GM

1. On this Mac, start the dev server (the agent session does this):
   `npm run dev --prefix /Users/wcb/personal/dnd/scripts/vtt/owlbear/extension`
2. In Chrome, open owlbear.rodeo, signed in. Go to your **Profile** page and
   choose **Add Custom Extension**. Paste
   `http://localhost:5173/manifest.json` and confirm. Use `localhost`:
   Owlbear's content security policy blocks `127.0.0.1`. The add button is the
   plus sign in the window that **Manage** opens, under Extensions.
3. Open the room **the tense swamp**. Open the three-dot menu at the bottom
   left, choose **Extensions**, and switch **Nila pilot loader** on.
4. If Chrome asks whether owlbear.rodeo may **access other apps and services
   on this device** (local network access), choose **Allow**. If no prompt
   appears and the extension stays blank, open Chrome's site settings for
   owlbear.rodeo and set **Local network access** to Allow, then reload.
5. Open the scene made from `Hunt_Battlefield_I`. Click the Nila pilot icon in
   the toolbar; the log should say `agent bridge on`. The agent session can now
   check `state` and send commands.

If the log never says the bridge is on, check that the extension was added from
the `localhost` address. If it was, Owlbear or the browser is blocking the
iframe's connection to this Mac: record it. The fallback is a hosted relay over `wss://`, which is
internet-facing and needs separate approval.

## Notes

- Owlbear's own Initiative Tracker only lists image tokens, so the circle
  stand-ins get the tracker's metadata but do not show in its list.
- Owlbear refuses commands sent faster than about ten in a quarter of a second.
  `src/patient.js` waits and sends the refused call again.
- The map grid sizes in the bundle are estimates (25 px per cell on Brauron, 73
  on the battlemap). Set them with Owlbear's grid tool and copy the values back
  into `bundle.py`.
- `npm test` runs the tests for the dev server plugin (dice, scene choice, request
  checks), the retry code and the character sheet's rules with Node's built-in test runner.
