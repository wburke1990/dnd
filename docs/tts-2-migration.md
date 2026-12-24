# TTS 2.0 migration

Tabletop Simulator 2.0 (v20.0.x) came out in December 2026. Our save's scripts
had to change to run on it. This file lists what changed, the save that carries
the fixes, and the tests to run at the table.

## Sources

- Patch notes: <https://tabletopsimulator.com/news/patch-notes>
- Steam post "Tabletop Simulator 2.0 - A Message from the Creator and Our
  First Five Updates", read through
  <https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=286160&count=20&maxlength=0>

The rules in the patch notes that affect this save:

- Every player and the host must run the same version. On 12/22 that was
  v20.0.7.
- The host approves table scripts under **Chat → Permissions**. A script that
  has been edited needs approval again. "Remember approval for this table"
  keeps the approval between sessions.
- Release 11 (12/22): only Global, during setup, may install a script that
  itself writes scripts, and only on a piece it has just spawned. An object
  script that installs one is blocked.
- Release 5 (12/16): `getAttribute` returns new values at once, and a mini can
  answer `nil` where 14.x answered with text.
- The legacy Steam branch runs v14.2.2: Properties → Game Versions & Betas →
  legacy. `TS_Save_24` (12/9) is the last save made before 2.0.

## Fixes

The fixes are in `TS_Save_25` ("temp") and in `tts/lua/TS_Save_19/`.

| Script | Change | Test |
| --- | --- | --- |
| Mini Injector `f211ac`, tracker | The tracker skips a mini that errors and names it in chat. It finds its own panel by id instead of reading each mini's UI. | `init_tracker_harness.lua` |
| Mini Injector `f211ac`, injection | A mini asks the injector to install its movement script. The version stays 4.8.0, so minis already on the table keep their scripts. | `inject_runtime.lua` |
| OneWorld Hub `55c90c` | After reloading a map floor the Hub keeps the new handle and waits for it to spawn before calling it. | `hub_reload_runtime.lua` |

## Manual tests

Run these in TTS 2.0 on `TS_Save_25` ("temp"). Quit TTS fully first, then load
"temp" by name. An autosave can hold the old scripts.

1. **Script approval.** On load, open Chat → Permissions and allow the table,
   with "Remember approval for this table" ticked. Note which scripts it lists.
2. **Initiative.** Roll initiative with the party and at least one monster on
   the map. Every mini with initiative turned on appears, sorted by initiative. Step forward and back with the
   buttons and the hotkeys. Change HP from the tracker. Reset. Any orange
   "Initiative skipped" line in chat names a mini and an error; copy it.
3. **New mini.** Drop a mini with no script onto the injector set to INJECT. It
   gets the HP bar. Pick it up: the movement ruler appears and measures.
   Drop it: the ruler disappears. Roll initiative: the new mini is listed.
4. **Old mini.** Pick up a PC mini injected before 2.0. The movement ruler
   appears.
5. **Map switch.** In the OneWorld Hub, switch maps twice, then go Home. The
   floor image changes each time and the map name on the Hub matches.
6. **Parent View.** Enter and leave Parent View on a map that has one.
7. **Pack and Build.** Pack a map, Clear, then Build it again. The pieces come
   back where they were.
8. **Other players.** A second player joins on v20.0.7 and sees the table, the
   minis and the map.

Report what each test showed, and any red error text in chat.

## Not yet fixed

Each of these needs a table test before it is changed.

- **Weather Effects** (`3b705d`) marks its effects by installing a script on
  them. If TTS blocks that, Clear leaves the effects on the table.
- **Kicker** (`d59dd8`) writes its data into its own script, then destroys the
  object. If the write is blocked, the data is destroyed with the object.
- **"Tra" transfer bag** (`c30535`) writes map data onto a cloned map token
  during import.
- **Projector** (`a5d8c5`), **3D Gridlines** (`3f7cab`) and **Bag Explorer**
  (`23e813`) each replace the Global UI or its images, and the script that loads
  last replaces what the others set.
- **Zone Protection** (`01867d`) reloads a piece someone holds, to make them
  drop it.
- **Dice rollers** (`1b743b`, `6bb4bd`) may print a warning on each roll.
- On load the Hub fetches the vBase script from GitHub when the vBase is
  missing. TTS 2.0 asks the host to allow network access first.
