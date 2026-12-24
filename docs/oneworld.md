# OneWorld Hub — State Model & Map Import

The OneWorld (OW) Hub is a custom in-save TTS system used in both Nila
(`TS_Save_18`) and staging (`TS_Save_19`) to register, switch between,
and spawn/pack named "maps" (e.g. *Nila*, *Wizards_Tower*, *Maalm*,
*Dockside City*). Map state lives in the **save JSON Description
fields**, not in `LuaScriptState`.

This doc covers:
1. The stable GUIDs and three-piece registration model.
2. The script that imports a new map from a donor save.
3. The Hub-fork edits that diverge from upstream Borbold OW.

## Stable GUIDs

Hold across both Nila and staging:

- **Hub**  `55c90c` (Custom_Token, nickname `OW_Hub`)
- **aBag** `966e1c` (Bag — registered `SBx_<Name>` icon tokens live in
  `ContainedObjects`, JotBase registry lives in its `LuaScript`)
- **mBag** `c30535` (Bag, nickname `Tra`, description `_OW_mBaG` —
  holds the `OWx_<Name>` content bags)
- **wBase** `1053f5` (Custom_Token, nickname `_OW_wBase`)
- **vBase** `7722b8` (Custom_Token)

Registered map GUIDs (in `aBag.LuaScript` JotBase lines):
Nila `afb258`, Wizards_Tower `811bc1`, Maalm `e36d30`,
Tomb_2 `ec9fd3`, Suartleheim_E `ae806c`, Nila_Labelled `6a8217`,
Valley_Kings `14c578`, Desert `43c681`, Tomb_0/1/3 `fb0696`/`01d3f9`/`e6834b`.

**Known broken pointer (as of 2026-06):** `SBx_Wizards_Tower` points
at OWx GUID `1cfa04`, which doesn't exist anywhere in `TS_Save_19.json`.
Its Build would crash with `<ButtonBuild>: Value cannot be null` —
pre-existing issue, unrelated to imports.

## Three-piece map registration

Adding a new map means wiring all three pieces or the Hub
crashes / hides the Build button:

1. **`OWx_<Name>` Bag inside `mBag.ContainedObjects`** — the packed
   content. `ButtonBuild` calls
   `mBag.takeObject({guid = SBx.Description})`, so a content bag stored
   anywhere else (top-level, in some other bag) crashes Build with
   `<ButtonBuild>: Value cannot be null`. The OWx bag's own
   `Description` should be **empty** — working examples like
   Wizards_Tower's `1cfa04` have it empty, and the Hub doesn't read it
   for linkage.

2. **`SBx_<Name>` Custom_Token inside `aBag.ContainedObjects`** with:
   - `Description = <OWx bag GUID>` — the linkage `cbGetBase` reads
   - `CustomImage.ImageURL = <floor image>` — painted onto wBase on click
   - non-empty `LuaScript` containing per-child position manifest lines
     `--<child_guid>,posX,posY,posZ,rotX,rotY,rotZ,1\n`. The Build button
     is **gated by `aBase.getLuaScript() != ""`** (`SetUI` predicate
     around L295). Floats MUST avoid scientific notation; manifest scale
     lives on each child's `Transform.scaleX/Y/Z` in the OWx bag itself,
     NOT in the manifest.

3. **JotBase line in `aBag.LuaScript`** matching format
   `--<sbx_guid>,<map_name>,{1.85;1;1.85},{25.00;1;25.00},0,0,2,0,`
   (followed by `(x;z)(w;h)@<linked_guid>,` per cross-link if linked).

## Three load-bearing Description pointers

- **`aBag.Description = "_OW_aBaG_<guid>"`** — the **home** map
  (`treeMap[1]`). After the Hub-fork Init/Home/Back fixes, this is the
  one true source for "what map should Init land on". Strip the 9-char
  prefix with `string.sub(desc, 10)` to get the bare GUID.
- **`wBase.Description = "<guid>"`** — the **currently selected** SBx.
  `cbGetBase` updates this on each map switch. `onLoad` seeds `aBase`
  via `getObjectFromGUID(wBase.getDescription())` — which returns nil
  if the SBx is stowed in aBag, hence the Hub-fork workaround using
  `homeGuid`.
- **`Hub.LuaScriptState.OWEnable`** — if true, `onLoad` auto-runs
  `ContinueUnit` and resumes. Set to false to land on the Init screen.

## Hub-fork edits (diverge from upstream Borbold OW)

Both `tts/lua/TS_Save_18/55c90c.lua` (Nila) and
`tts/lua/TS_Save_19/55c90c.lua` (staging) carry the first four local edits;
staging also carries the fifth:

1. `ButtonNew` spawns Custom_Token with a hard-coded URL
   (`raw.githubusercontent.com/ColColonCleaner/TTSOneWorld/main/table_wood.jpg`)
   instead of `CONFIG.IMAGE_ASSETS.NEW_MAP_TOKEN`.
2. `TogleEnable`'s first-activate branch (`not vBaseOn`) pulls the home
   SBx out of `aBag` via `GetBase(homeGuid)` if PutVariable left
   `aBase` nil. Fixes the upstream bug where Init opens in the "no map"
   view when the home SBx is stowed.
3. `ButtonHome` no-aBase branch defaults to `GetBase(homeGuid)`
   instead of `treeMap[2]` (which is just the first line of
   `aBag.LuaScript` — Tomb_2).
4. `ButtonBack` no-aBase branch likewise defaults to home instead of
   the last `treeMap` entry.
5. `reloadBases` (12/23, for TTS 2.0) replaces each `vBase.reload()` /
   `wBase.reload()` in `NoBase`, `cbGetBase` and `ButtonParent`. It keeps the
   handle that `reload()` returns, waits until both bases have finished
   spawning, then calls `SetUIText` on the new vBase and runs `cbTObj`.
   Upstream called `SetUIText` on the old handle on the next line, which TTS
   14.x allowed. `scripts/tests/lua/hub_reload_runtime.lua` tests it. Copy it
   to Nila after it has been tested in staging.

`homeGuid` in edits 2 to 4 is derived from
`aBag.Description` (format `_OW_aBaG_<guid>`):
`local homeGuid = string.sub(aBag.getDescription(), 10)`.

One more edit is in the mBag script (`tts/lua/TS_Save_19/c30535.lua`, 9/23):
objects tagged **`noPack`** stay on the table through Build, Clear and switching
maps. Upstream reads the tag only in the Hub's Pack-button zone scan; Clear and
switch act only on the GUID list `ss` recorded at Build. `UnderPack` now leaves `noPack` objects out of `ss`, and
`DoClear`/`DoPack` skip them through `PackTarget`. The old PC copies were taken
out of the Wizards_Tower map bag and its SBx manifest so a Build spawns
one copy of each mini. Copy this edit to Nila (`TS_Save_18`) after it has been tested in
staging.

### The script edit and the tag both have to be in the save

**Tag each mini. The script edit keeps a mini on the table only if the mini
carries the tag.** Temp (`TS_Save_24`) was recorded on 9/23 as carrying the mBag edit. On
9/29 its mBag script was upstream: its Hub had `shouldPackItem`, its mBag was upstream — no
`PackTarget`, no guard in `UnderPack` — and every PC mini carried an empty `Tags`
array. Check the save rather than the note; a `grep` for `PackTarget` in the mBag
script and for `noPack` in the minis' `Tags` shows whether both are present.

**Clear reads the `ss` list and Pack scans the map zone, so Clear leaves an
untagged mini on the table and Pack puts it in the map bag.** A mini placed by hand was never in `ss`,
so Clear does not destroy it. The Hub's Pack button acts on every object in the
zone, so Pack puts the mini in the map bag. A later Build re-spawns it through
`UnderPack`, which writes it into `ss`, and the next Clear destroys it.

**A mini that is already inside a map bag stays there until it is taken out.**
On the next Build of that map it spawns and is left out of `ss`, so it stays on
the table through every Clear and Pack. Each Build adds another
copy to the table. Take those copies out of the OWx bag and its SBx manifest, as
the Wizards_Tower copies were taken out.

If a future task asks to update the Hub Lua, edit the per-save file
directly. The two save forks are kept in sync by copying staging → Nila
after verification. **Don't re-derive a "clean" Hub from upstream** —
you'll lose the five Hub edits above. The mBag edit lives in a different
object, so a Hub re-derive keeps it. Replacing the mBag script from upstream
loses it.

## Importing a new OW map

`scripts/dnd_tools/import_ow_map.py` registers an `OWx_<Name>` content
bag from a donor save (e.g. `docks` / `TS_Save_23.json`) into a target
save so the Hub can build it. It wires up all three pieces atomically,
handles GUID collisions, and is idempotent.

```
uv --directory /Users/wcb/personal/dnd/scripts run python -m dnd_tools.import_ow_map \
    "<donor save path>" "<target save path>" "<output save path>"
```

CLI flags `--owx-guid`, `--map-name`, `--sbx-image-url`, `--abag-guid`,
`--mbag-guid` override autodetection. Output goes to a new file
(refuses to overwrite the target in place). Re-running on an
already-imported target is a noop.

**Donor saves often carry dead asset URLs** that travel into the
import. See [tts-asset-debug.md](tts-asset-debug.md) for the cleanup
pattern.

### Listing what maps a save actually holds

**Read the JotBase registry, not the bag nicknames.** The registry is the
`--<sbx guid>,<name>,{...},{vbase...}` lines in `aBag.LuaScript`, and it is what
the Hub lists. Staging holds about 40 maps that way.

Searching for bags nicknamed `OWx_*` finds far fewer — seven, when this was got
wrong on 9/1 — because only maps imported by `import_ow_map` carry that prefix.
Maps built inside TTS are nicknamed **`Copy build map`**, or carry no nickname at
all, and Brick bar (`79e96f`, 398 pieces) is one of them. A nickname search omits
every map the user made by hand.

Some registry entries have no content bag: a map can be a painted floor image
with nothing on it. The region and tomb maps — `Nila`,
`Aar`, `Aal`, `Maalm`, `tomb1_entry` — are all image-only entries.

### Packing a raw Workshop map (`pack_ow_map`)

A map found on the Workshop loads as loose objects on a table, with no `OWx_`
bag for `import_ow_map` to find. `pack-ow-map` makes one.

```
uv --directory /Users/wcb/personal/dnd/scripts run pack-ow-map \
  "/Users/wcb/Library/Tabletop Simulator/Saves/TS_Save_25.json" \
  /tmp/haagen_donor.json --name Haagen --scale 1.5 \
  --exclude-name Chip_10 --exclude-nickname Commenditaire
```

**It selects by height.** A mod's pieces sit at different heights: the map on
the table around `posY` 0–2, the table model and its cabinets far below (−42 in
the save this was built against), hand zones and player aids above.
`--min-y`/`--max-y` change the height range; `--exclude-name` and
`--exclude-nickname` drop the game pieces sitting on the same table as the map.
Print the objects first — name, nickname, `posY` — and decide from that, because
each mod places its pieces differently.

**It scales the map, and leaves the Hub's floor alone.** `--scale` multiplies
every piece's position and its own size by one factor, so nothing changes size
relative to anything else, and the selection is then centred on the origin,
where the Hub places its floor. Import with no `--vbase` and the floor stays at
its default 25.

**Sizing the floor to the map instead does not work.** Haagen was first imported
that way, with a per-map number fed to an
`import_ow_map --vbase` flag: 48 put the floor over the DM area and part of the
player seats, 10.5 left the floor inside the houses, and 21 was still too big.
At every value the floor either overhangs the map or is too small for it,
leaving buildings off the edge, because the map is whatever size it was built at
while the table is fixed. Two attempts to compute that number from the map's span — the span
itself, then span/4.1 from three plate-fitted maps — were both artifacts of a
small sample; span over vBase across the maps in staging runs from 1.2 to 4.5.
The `--vbase` flag was reverted.

**To correct the scale, multiply `--scale` by the correction factor and
re-pack.** Build it, look at the map against the floor, and adjust by however
far off it is. Because the transform is uniform, the map keeps its proportions
and stays centred. Haagen uses 1.5.

The map also needs a floor image, since a raw mod has no `_OW_wBase`. Staging's
stock SBx tokens already have floor images — `SBx_Cobble`, `SBx_Grass`,
`SBx_Dirt`, `SBx_Stone`, `SBx_Wood Table` and the rest — so copy a working URL
from whichever fits and pass it as `--sbx-image-url`.

**Check whether the map already includes a floor surface before picking a ground
texture.** Haagen's buildings sit on their own paved surface, and the cobbles
painted underneath showed through around it; its SBx now carries `SBx_Wood
Table`'s image, a wood-table texture instead of a second ground surface. Use the
ground textures only on maps whose scenery sits on bare floor. To swap later,
change one field: `CustomImage.ImageURL` on the map's SBx token. No re-import.

Prune afterwards exactly as below; a Workshop map can have fewer dead asset URLs
than a library donor (Haagen: zero dead of 35 probed).

### Floor images need padding, even at the right aspect ratio

OneWorld clips the edges of the floor image it displays, so an image that is
exactly 1600 × 945 still loses its outer band on the table. BlueWater Inn's floor
arrived at exactly that size and a lot of it was cut off in play. The fix is
`pad-maps`, which keeps the 1600:945 aspect and insets the content by 10% a side
(raised from 5% after 5% still got clipped):

```
uv --directory /Users/wcb/personal/dnd/scripts run pad-maps maps/<floor>.png
```

A 1600 × 945 source comes out 2000 × 1181 with the original centred.

**The padded image has to be hosted, and not from the repo** — see
[tts-asset-debug.md](tts-asset-debug.md) → *Hosting a replacement asset*. For a
one-off, upload it through TTS Cloud from inside TTS and paste the resulting
`steamusercontent-a.akamaihd.net` URL into the map's SBx token
(`CustomImage.ImageURL`). `maps/` is gitignored, so padded floors stay local.

**Padding changes the alignment.** When the floor image is a drawn plan the 3D
pieces stand on, the pieces no longer line up. The drawn content now covers 80%
of the image it did before, so the map needs scaling by about 0.8 to stay on it —
`adjust-ow-map --scale 0.8`. Pad first, then align.

### Turning or resizing a map that is already in a save (`adjust_ow_map`)

A library map arrives at whatever size and orientation its author left it, and a
wrong size or orientation is visible after a Build. Removing and re-importing to
fix that loses the prune and the floor image, so adjust it in place:

```
uv --directory /Users/wcb/personal/dnd/scripts run adjust-ow-map \
  "<save>" /tmp/out.json --owx-guid 1fd7e3 --rotate 180 --scale 0.88
```

**A registered map keeps its geometry in two places**, and both have to move: the
`Transform` on each piece in the `OWx` bag, and the position manifest in the
`SBx` token's `LuaScript`, which is what the Hub reads when it spawns them.
Editing the bag alone changes nothing on the table. `adjust-ow-map` rewrites the
pieces and regenerates the manifest from them.

**Rotate the map, not the floor.** The painted floor can only be turned by
editing and rehosting its image, which needs TTS; the map is rotated by
`adjust-ow-map`. A floor that comes out 180° off is fixed by rotating the map
180°. BlueWater Inn needed this.

**Scaling is uniform**, on the same terms as `pack_ow_map` — position and size by
one factor, Y with them.

**Aligning a map to a drawn floor plan: use grid-square measurements to compute
the scale.** When the floor image is a battlemap the 3D pieces stand on, the map
must line up with the grid the pieces stand on, and you can only judge alignment
by looking at it in game. Ask how far off it is **in grid squares**, then
convert: a piece at the map's edge moves half the span change, so one square of
error is worth twice its width in span. Two measurements give the conversion —
change the scale, ask again, and the difference between the two readings gives
the units per square. BlueWater Inn came out at **12.8 units of span per 5 ft
square**, and took three more scale adjustments to get right. Estimating the
number from the image took four adjustments and did not work.

**The one calibrated size is Haagen**, which sits correctly on the default floor
at a span of about 63 × 42. Scaling another map so its long axis lands near 63 is
a reasonable starting scale; BlueWater Inn went from 71.4 to 62.9 that way. A map much longer than it is wide will still leave bare floor at the
sides, since the floor is square and uniform scaling cannot change an aspect
ratio.

### Repeatable recipe: importing from the "One World maps" library

The main donor we pull from is **`TS_Save_22.json` ("22 - One world
maps")** — a flat library of 270+ self-contained `OWx_` map bags,
catalogued in
[`../tts/one-world-maps-inventory.md`](../tts/one-world-maps-inventory.md)
(grouped by theme, each with its bag GUID). The user picks maps by
name/GUID from that file; we import into **staging (`TS_Save_19`)** for a
test load, and they save in TTS if it looks good. This flow runs often —
follow it verbatim:

1. **Get each map's floor image.** TS_Save_22 has no single `_OW_wBase`,
   and every map carries its own floor on its nested `SBx_` token — so
   pass `--sbx-image-url` **explicitly per map** (autodetect would paint
   one image on all of them). Ask `tts-inspector` for each chosen bag's
   nested `SBx_*.CustomImage.ImageURL`.
2. **Back up staging first:** `cp` the live `TS_Save_19.json` to `/tmp`.
3. **One `import_ow_map` run per map, chained through `/tmp`** — the
   output of run N is the target of run N+1:

   ```
   uv --directory /Users/wcb/personal/dnd/scripts run python -m dnd_tools.import_ow_map \
     "/Users/wcb/Library/Tabletop Simulator/Saves/TS_Save_22.json" \
     "<target: live TS_Save_19.json for run 1; the prior /tmp output after>" \
     "/tmp/ow_import_N.json" \
     --owx-guid <bag GUID from the inventory> \
     --sbx-image-url "<that map's floor image>"
   ```

   Idempotent (re-importing a present map is a noop); mints fresh GUIDs
   on collision; wires the OWx bag into `mBag`, the new `SBx_` into
   `aBag`, and a JotBase line into `aBag.LuaScript`.
4. **Prune dead assets from every imported map — ALWAYS, not optional.**
   The import copies the donor bag verbatim, and these donor maps ride
   decayed hosts (see the dead-link gotcha below), so a raw import drops
   **dozens** of dead URLs into staging and TTS greets the user with a wall
   of "Failed to import asset" spam (a single map had 17–25 dead URLs in
   practice). Run `clean_ow_map prune` once per imported OWx GUID, chained
   through `/tmp` the same way — the output of prune N is the input of
   prune N+1, starting from the last import temp:

   ```
   uv --directory /Users/wcb/personal/dnd/scripts run python -m dnd_tools.clean_ow_map \
     prune "<prior temp>" "/tmp/clean_N.json" --owx-guid <bag GUID>
   ```

   It GET-probes each asset URL (200-but-HTML counts as dead), removes
   dead meshes/assetbundles + their manifest lines, and blanks dead
   textures. Note the per-map `objects_removed` it prints and **flag any
   map that lost a lot of pieces** — a map can come out sparse if many of
   its meshes rode a now-dead host (only ever removes what wasn't
   rendering anyway, but tell the user so they can eyeball it).
5. **Swap the final PRUNED temp into staging:**
   `mv /tmp/clean_<last>.json "/Users/.../Saves/TS_Save_19.json"`.
   The user then loads "19 - staging" **fresh** in TTS and Builds each map.

**Verify before handing off** (the import rewrites the whole save, so
confirm it dropped nothing):
```
rg -oc '"GUID": ?"55c90c"' <save>   # Hub present (1)
rg -oc '"GUID": ?"966e1c"' <save>   # aBag present (1)
rg -oc 'OWx_<Map Name>'    <save>   # each new bag = 1
rg -oc '<new SBx GUID>'    <save>   # each = 2 (token + JotBase line)
```

**Gotchas learned doing this:**
- **Output is compact JSON, so the file SHRINKS even as it gains maps**
  (e.g. 173 MB pretty-printed → 73 MB compact). That's formatting, not
  data loss — TTS loads it fine. Don't panic at the smaller size; run the
  greps above instead.
- **Black-placeholder floors.** Some donor maps (e.g. *Nonspecific Inn*)
  ship a plain black image as the floor plate
  (`coolbackgrounds.io/...pure-black-background`). They Build fine but
  render a black floor under the pieces — flag it for the user to eyeball.
- **Dead-link assets — and the kind that CRASHES the Build.** Many donor
  maps ride decayed hosts (photobucket, deviantart `orig00`,
  general-chaos.com, 3dstudio-max.com, coolbackgrounds.io) and aging
  Steam UGC. A dead *texture* (a CustomMesh Diffuse/Image URL) is only
  cosmetic — the piece renders blank. But a dead **`Custom_Assetbundle`**
  is fatal: TTS feeds the bad payload to the bundle decompressor, throws
  `Failed to decompress data for the AssetBundle 'Memory'` mid-build, and
  OneWorld closes **without clearing or spawning the area** (exactly the
  "Build broke / won't clear" symptom). The usual offender is a
  Google-Drive `uc?export=download` URL that has flipped to an HTML
  sign-in interstitial — a GET returns `<!doctype …>` instead of magic
  bytes `UnityFS`. Diagnose by GET-probing each `Custom_Assetbundle`
  child's `AssetbundleURL` and checking the first bytes; fix by deleting
  the offending child from the content bag **and** its line from the SBx
  position manifest (a dangling manifest entry can itself break the
  build), or rehost the bundle. Harden keepers with `tts assets backup` /
  `tts assets rehost` — see [tts-asset-debug.md](tts-asset-debug.md).
  Repointing a *texture* is self-propagating in-game: TTS de-dups custom
  assets by URL, so editing one object's Diffuse/Image URL in TTS
  auto-updates **every** object that shared the old URL. Fixing one brick
  wall re-skinned all 83 at once — no save edit or per-object work needed
  (confirmed live on the "Brick bar" tavern import). So for a shared dead
  *texture*, the fastest fix is often to hand the user a working image URL
  and have them edit a single piece; reserve the save-level batch edit for
  dead *meshes/assetbundles*, which don't self-propagate the same way.
- **Stay prompt-free.** The TTS install dir
  (`/Users/wcb/Library/Tabletop Simulator`) is whitelisted in
  `.claude/settings.json` → `permissions.additionalDirectories`, so
  `cp`/`mv`/`uv`/`tts` against saves there don't prompt. Keep all map work
  inside that dir and `/tmp`, and **don't** wrap the import in `for`-loops
  or `$var` paths — the analyzer prompts on those regardless of allowlist
  (CLAUDE.md). Run the per-map commands as flat, literal-path lines.

### Floor-plate fitting (automatic, in `import_ow_map`)

The JotBase line's **second** brace-triple is the **vBase scale** — the size
of the visible floor plate the Hub paints the SBx image onto (`55c90c.lua`
`cbGetBase` → `vBase.setScale(scalevBase)`; it's parsed as an independent
`{x;y;z}`, so non-uniform is honoured, but we don't need that). The old
importer hard-coded `{25.00;1;25.00}` for every map, which made the painted
floor **~40% too big** — it overhung the built surface (the "floor bigger than
the objects" / offset symptom on Canyon Cave, Desert Cave, Rocky Path, …).

The **wrong fix** is sizing the floor to the object bounding box: object
*centres* ignore that a big surface mesh extends past its own centre, and the
box's aspect ratio rarely matches the 1.69:1 floor image, so it never sits
flush. The **right rule** — now automatic in `import_ow_map`
(`detect_floor_plate`): every OW battle map contains its **own floor plate**,
the largest **flat** tile(s) (big `scaleX/Z`, tiny `scaleY`; ~18 in practice,
vs `<=8` for props). Set the vBase scale to that tile's scale and **recenter
all pieces on the plate's centre** (the Hub paints vBase at the origin). Then
the painted floor is exactly the same size and position as the built surface —
flush, uniform, no image distortion. Maps with **no** detectable flat plate
(`< PLATE_MIN_SCALE`) fall back to `DEFAULT_VBASE = 25` with no recentering
(old behaviour), so plate-less maps aren't disturbed. The import output prints
`Floor: fitted to plate, vBase <n>` or `no plate detected`.

To retrofit a map imported **before** this fix (or one whose plate the
heuristic misses), the manual move is: read the bag's pieces (largest flat
`scaleX/Z` = the plate), set that map's JotBase vBase triple to the plate
scale, and shift every piece + its SBx manifest line so the plate centre lands
on the origin.

## Removing or dead-asset-pruning an imported map

`scripts/dnd_tools/clean_ow_map.py` is the companion/inverse of the
importer, for the two things you do after eyeballing a freshly imported
map in TTS. Both ops are idempotent, write to a new output file (refuse
in-place overwrite), and chain through `/tmp` like the importer.

- **Don't want the map** → `remove`. Deletes all three pieces (OWx bag
  from `mBag`, SBx token from `aBag`, JotBase line from `aBag.LuaScript`).
  Identify by `--owx-guid` or `--sbx-guid`.

  ```
  uv --directory /Users/wcb/personal/dnd/scripts run python -m dnd_tools.clean_ow_map \
    remove "<in save>" "/tmp/clean_1.json" --owx-guid <owx GUID>
  ```

- **Keep the map but kill "Failed to import asset" spam** → `prune`. With
  no `--dead-url`, it GET-probes every asset URL in the map's OWx subtree
  (200-but-HTML counts as dead, catching the failures the Player.log
  *misses* — see [tts-asset-debug.md](tts-asset-debug.md)), then per piece:
  a dead **mesh/assetbundle** → remove the object + strip its SBx manifest
  line (it can't render anyway); a dead **texture** on a live mesh → blank
  just that field (piece still spawns, TTS never fetches the dead URL). Net:
  zero dead fetches, every renderable piece kept.

  ```
  uv --directory /Users/wcb/personal/dnd/scripts run python -m dnd_tools.clean_ow_map \
    prune "/tmp/clean_1.json" "/tmp/clean_2.json" --owx-guid <owx GUID>
  ```

  Pass explicit `--dead-url <U>` (repeatable) to skip probing when you
  already know the bad URLs (e.g. from the Player.log curl errors). Verify
  the result by re-running the probe (0 dead) and `mv` the final temp into
  `TS_Save_19.json`, same as the import flow.

## Planned (deferred): script a new OW map from a padded image

Goal: a script that takes one of `maps/padded/*.png` and builds it into a
**new** OW map (floor plate + `SBx_`/`OWx_` three-piece registration) in
staging, so we stop doing it by hand.

The blocker is **hosting the floor image at a public URL TTS can fetch**:

- **Steam Cloud UGC is not scriptable.** The
  `steamusercontent-a.akamaihd.net/ugc/…` URLs are minted by Steam Remote
  Storage *through the TTS client* (Steamworks SDK bound to TTS's app id);
  there's no external API to push a file and get one back — only TTS's
  in-client Cloud Manager UI does it. So we can't reuse Steam.
- **Committing the PNG files to git doesn't scale.** Rate estimate (2026-07): 6
  sessions in, ~30 maps touched ≈ **5 maps/session**; at 1 session/week ×
  3 years (156 sessions) that's **~780 maps ≈ ~1.5 GB** of floor images.
  On `main` that bloats history forever on every clone (same reason the
  big saves aren't committed). Per-map manual external URLs defeat the
  "save manual time" point.

**Decision:** host floor images on **Cloudflare R2** (S3-compatible, zero
egress, ~free at this size), one scripted upload per image → stable public
URL → feed that URL as the `--sbx-image-url` of a new-map builder (the
`import_ow_map` three-piece wiring is the model; the new part is
synthesizing a bare OWx bag + SBx floor tile from scratch instead of
copying a donor bag). **Deferred** — set up the R2 bucket + creds first,
then build the script. Until then, new maps are still made by hand in TTS.

## Edit workflow for the Hub or aBag Lua

```
# 1. Unpack — extracts per-object Lua + manifest to tts/lua/<save>/
uv --directory /Users/wcb/personal/dnd/scripts run tts unpack TS_Save_19

# 2. Edit tts/lua/TS_Save_19/55c90c.lua (or whichever object)

# 3. Pack directly into the live TTS install — don't write to tts/saves/,
#    which is uncommittable until the LFS-vs-gitignore call (CLAUDE.md).
uv --directory /Users/wcb/personal/dnd/scripts run tts pack TS_Save_19 \
  --out "/Users/wcb/Library/Tabletop Simulator/Saves/TS_Save_19.json"

# 4. (If editing non-Lua state) walk ObjectStates + ContainedObjects in
#    Python and patch Description / LuaScriptState fields. jq can read
#    them but mutating a 156 MB file in jq is awkward.

# 5. Commit only the changed Lua file. The save itself stays untracked.
```

The big saves (`TS_Save_18`, `_19`, `_20`, `_AutoSave`) are ~157 MB
pretty-printed — **never `Read` them**. Always `jq`-project specific
keys or unpack first.

## The OW map library vs. the Hub-registered maps

Two distinct lists — don't confuse them:

- **Hub-registered maps** (the ~11 GUIDs above) are the maps actually
  wired into Nila/staging and switchable from the Hub.
- **The full OW map library** we catalogued lives in
  [`tts/one-world-maps-inventory.md`](../tts/one-world-maps-inventory.md):
  the **272-bag `OWx_` donor library** from `TS_Save_22` ("22 - One
  world maps"), grouped by theme (Barovia, Sharn, Dark Sun, dungeons,
  caves, tombs, cities, …). These are *importable* via `import_ow_map`
  but aren't live until imported. **When someone refers to a map we
  "tried out" that isn't in the Nila save, it's almost certainly one of
  these** — search that inventory, not the Hub registration. But **most of
  those 272 have never been opened**: only the ~14 in that file's **Opened
  maps** table have actually been inspected; the rest are name + GUID only.
  Never infer an unopened map's contents from its nickname (the labels are
  routinely wrong — a "smithy" that's a forest). If the contents matter,
  import it to staging and look before trusting the name.

## Fog of war is a tool, not a map property

Fog of war is **not** a feature of any individual map. It's the
**OneWorld Fog-Of-War Spawner** token (nickname `OneWorld Fog-Of-War
Spawner 2.5.0`, GUID `04638a` in `TS_Save_18`; script in
`tts/lua/TS_Save_18/04638a.lua`). It is **map-agnostic**:

- Its one **"FoW" button** spawns a native TTS `FogOfWar` zone sized to
  the currently deployed OW map's bounds (reads `_OW_vBase`;
  `getMapVars` falls back to default 95×72 if no map is out). The fog
  floats just above the map surface and hides objects beneath it;
  players reveal it the standard TTS way as their color's pieces move
  through.
- Right-click menu: **Remove All Fogs** (destroys every `FogOfWar`
  object on the table), **Hide OW Minimaps**, **Hide OW Hub** (drop
  locked dark cover zones over those).

So the backup fog-of-war workflow is map-independent: deploy any map →
press **FoW** → reveal by exploring → **Remove All Fogs** to reset.

### How you actually reveal fog (the part that isn't obvious)

Fog in TTS is **not cleared by clicking it** — it's revealed by *moving an
object through it*, and reveal is tracked **per player color**:

- Right-click a mini → **Toggles** → check **Reveal Fog Of War**. That mini
  now clears a circle of fog around itself as it moves, instead of being
  hidden by the fog. Right-click again to set the **visibility range** and
  **which color** the reveal is for.
- **Black = All** for fog: a reveal set to Black is seen by *every* player —
  what you want for a shared party map. A specific color reveals only for
  players seated in (or teamed with) that color.
- The **GM / Black seat sees through all fog automatically**.
- A player who is a **spectator / not seated in a color**, or whose piece
  isn't set to Reveal, sees only black with no way to clear it — the usual
  "I can't make the fog go away" symptom.
- The spawner leaves **ReHide Objects off**, so revealed areas stay revealed.
  (Turning it on makes fog re-close wherever no revealer has line of sight —
  true dynamic fog, more fiddly.)

An object shows through fog for everyone if its **`IgnoreFoW`** flag is true.
Only the PC minis should be flagged that way — see below.

### Keeping imported maps fog-honest (`IgnoreFoW`)

Donor maps occasionally ship pieces with `IgnoreFoW = true`, which leaves
chunks of a supposedly-hidden map permanently visible. `import_ow_map` now
forces **`IgnoreFoW = false` on every imported piece automatically** (it
reports `Fog: N IgnoreFoW piece(s) cleared`), so going forward only the minis
*we* mark by hand are ever fog-immune. To retrofit a map imported before this
landed (or any OWx bag), run the `defog` op — same chain-through-`/tmp` shape
as `prune`/`remove`:

```
uv --directory /Users/wcb/personal/dnd/scripts run python -m dnd_tools.clean_ow_map \
  defog "<in save>" "/tmp/defog_1.json" --owx-guid <OWx GUID>
```

Idempotent; prints `fog_immune_cleared: N`. `mv` the final temp into
`TS_Save_19.json` like the other clean ops.
