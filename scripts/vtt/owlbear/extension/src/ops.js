// SDK operations shared by the popover (main.js) and the background page
// (background.js). Every function here assumes OBR.onReady has fired.
//
// SDK calls were checked against @owlbear-rodeo/sdk 3.1.0 as installed
// (lib/api and lib/builders), Dec 2026.

import OBR, { buildImage, buildLabel, buildShape } from "@owlbear-rodeo/sdk";
import { patient } from "./patient.js";

export const sceneItems = patient(OBR.scene.items);
const sceneGrid = patient(OBR.scene.grid);
const notification = patient(OBR.notification);
const viewport = patient(OBR.viewport);

export const NS = "nila.dnd.pilot";
export const STATS = `${NS}/stats`;
export const INIT = `${NS}/initiative`;
// Marks the name/HP labels and the roll label this extension adds, so state
// reports can leave them out.
export const OWN = `${NS}/own`;
// Owlbear's own Initiative Tracker stores {count, active} under this key. It
// only lists IMAGE items, so the circle stand-ins do not show there.
export const OBR_TRACKER = "rodeo.owlbear.initiative-tracker/metadata";
export const PARTY = `${NS}/party`;
// Popover and background pages share logs on this local broadcast channel.
export const LOG_CHANNEL = `${NS}/log`;
const ROLL_LABEL_ID = `${NS}/roll-label`;

const d20 = () => 1 + Math.floor(Math.random() * 20);
const fileStem = (path) => (path ?? "").split("/").pop().replace(/\.[^.]+$/, "");
const labelId = (id) => `${id}-label`;

// ---- Finding items ----------------------------------------------------------

/** One item by id or by exact name (case ignored). Throws if none. */
export async function resolveItem(ref) {
  if (!ref) throw new Error("give an id or a name");
  const items = await sceneItems.getItems(
    (i) => i.id === ref || i.name.toLowerCase() === String(ref).toLowerCase(),
  );
  const real = items.filter((i) => !i.metadata[OWN]);
  if (real.length === 0) throw new Error(`no item called ${ref}`);
  return real[0];
}

// ---- Building items from bundle specs --------------------------------------

/** A name label above the token, or below it for a mount so its rider's shows too. */
function labelFor(spec, text, size) {
  const below = spec.layer === "MOUNT";
  return buildLabel()
    .id(labelId(spec.id))
    .name(`${spec.name} label`)
    .plainText(text)
    .position({ x: spec.position.x, y: spec.position.y + (below ? size / 2 : -size / 2) })
    .pointerDirection(below ? "UP" : "DOWN")
    .attachedTo(spec.id)
    .locked(true)
    .disableHit(true)
    .metadata({ [OWN]: true })
    .build();
}

function hpText(name, stats) {
  if (stats?.hp == null) return name;
  return `${name} ${stats.hp}/${stats.maxHp ?? stats.hp}`;
}

/**
 * Turn one bundle item into Owlbear items. An IMAGE spec with a matching
 * upload becomes an Image; anything else becomes a circle with a label.
 * MOUNT tokens (the hounds) are drawn twice as wide so they show behind
 * their rider.
 */
export function specToItems(spec, uploaded, origin = { x: 0, y: 0 }) {
  const placed = {
    ...spec,
    position: { x: spec.position.x + origin.x, y: spec.position.y + origin.y },
  };
  if (spec.type === "IMAGE" && uploaded) {
    // Keep the uploaded image's URL and size, and rescale the bundle's grid
    // in case Owlbear resized the image on upload.
    const image = { ...uploaded.image };
    const scale = image.width / spec.image.width;
    const grid = {
      dpi: spec.grid.dpi * scale,
      offset: { x: spec.grid.offset.x * scale, y: spec.grid.offset.y * scale },
    };
    return [
      buildImage(image, grid)
        .id(spec.id)
        .name(spec.name)
        .layer(spec.layer)
        .position(placed.position)
        .locked(spec.locked)
        .metadata(spec.metadata)
        .build(),
    ];
  }
  if (spec.layer === "MAP") return []; // no upload for the map: leave it out
  const stats = spec.metadata?.[STATS];
  const size = (spec.width ?? 150) * (spec.layer === "MOUNT" ? 2 : 1);
  const shape = buildShape()
    .id(spec.id)
    .shapeType("CIRCLE")
    .width(size)
    .height(size)
    .fillColor(spec.style?.fillColor ?? "#555555")
    .strokeColor("#ffffff")
    .strokeWidth(5)
    .name(spec.name)
    .layer(spec.layer)
    .position(placed.position)
    .metadata(spec.metadata)
    .build();
  return [shape, labelFor(placed, hpText(spec.name, stats), size)];
}

/** Image uploads already in the open scene, by lower-cased name. */
async function imagesInScene() {
  const images = await sceneItems.getItems((i) => i.type === "IMAGE");
  return new Map(images.map((i) => [i.name.toLowerCase(), i]));
}

/**
 * Place a bundle scene's items in the open scene.
 *
 * Images: the SDK cannot list the GM's uploads without opening the picker.
 * So an image is matched first against images already in the scene (by file
 * name or item name); with `pick: true` the picker opens for the rest. The
 * map is skipped if the scene already has one, and its position is used as
 * the origin for the tokens. Items whose id is already in the scene are
 * skipped. `replace: true` first clears every token this extension placed.
 * `fitGrid: true` resizes the scene's map to the bundle's grid; leave it off
 * once the grid has been set by hand.
 */
export async function loadScene(scene, { pick = false, replace = false, fitGrid = false, origin } = {}) {
  const inScene = await imagesInScene();
  const existingMap = (await sceneItems.getItems((i) => i.layer === "MAP"))[0];
  const report = { added: [], skipped: [], images: {}, map: null };

  let picked = new Map();
  const wanted = scene.items.filter((i) => i.type === "IMAGE" && !(i.layer === "MAP" && existingMap));
  const unmatched = wanted.filter(
    (i) => !inScene.has(fileStem(i.image.local_path).toLowerCase()) && !inScene.has(i.name.toLowerCase()),
  );
  if (pick && unmatched.length > 0) {
    const downloads = await OBR.assets.downloadImages(true, "", "CHARACTER");
    picked = new Map(downloads.map((d) => [d.name.toLowerCase(), d]));
  }
  const findUpload = (spec) => {
    const keys = [fileStem(spec.image.local_path).toLowerCase(), spec.name.toLowerCase()];
    for (const k of keys) {
      if (inScene.has(k)) return inScene.get(k);
      if (picked.has(k)) return picked.get(k);
    }
    return null;
  };

  const at = origin ?? (existingMap ? existingMap.position : { x: 0, y: 0 });
  if (existingMap) report.map = `kept the scene's map "${existingMap.name}"`;
  const mapSpec = scene.items.find((i) => i.layer === "MAP");
  if (fitGrid && existingMap && mapSpec) {
    const dpi = mapSpec.grid.dpi * (existingMap.image.width / mapSpec.image.width);
    await sceneItems.updateItems([existingMap.id], (drafts) => {
      for (const d of drafts) {
        d.grid.dpi = dpi;
        d.locked = true;
      }
    });
    report.map += `, resized to ${dpi} px per cell`;
  }

  if (replace) {
    const placed = await sceneItems.getItems(
      (i) => i.layer !== "MAP" && Boolean(i.metadata[STATS] || i.metadata[OWN]),
    );
    if (placed.length > 0) await sceneItems.deleteItems(placed.map((i) => i.id));
  }
  const present = new Set((await sceneItems.getItems()).map((i) => i.id));
  const items = [];
  for (const spec of scene.items) {
    if (spec.layer === "MAP" && existingMap) continue;
    if (present.has(spec.id)) {
      report.skipped.push(spec.name);
      continue;
    }
    const upload = spec.type === "IMAGE" ? findUpload(spec) : null;
    if (spec.type === "IMAGE") report.images[spec.name] = upload ? "matched upload" : "no upload: circle";
    const built = specToItems(spec, upload, spec.layer === "MAP" ? { x: 0, y: 0 } : at);
    if (built.length === 0) report.images[spec.name] = "no upload: map left out";
    items.push(...built);
    if (built.length > 0) report.added.push(spec.name);
  }
  await sceneGrid.setType(scene.grid.type);
  await sceneGrid.setScale(scene.grid.scale);
  const started = performance.now();
  if (items.length > 0) await sceneItems.addItems(items);
  report.ms = Math.round(performance.now() - started);
  report.itemCount = items.length;
  return report;
}

// ---- Moving and HP ------------------------------------------------------------

export async function moveBy(id, dx, dy) {
  await sceneItems.updateItems([id], (drafts) => {
    for (const d of drafts) d.position = { x: d.position.x + dx, y: d.position.y + dy };
  });
}

export async function moveTo(id, x, y) {
  await sceneItems.updateItems([id], (drafts) => {
    for (const d of drafts) d.position = { x, y };
  });
}

export async function setHp(id, hp, maxHp) {
  let name = id;
  let stats = null;
  await sceneItems.updateItems([id], (drafts) => {
    for (const d of drafts) {
      d.metadata[STATS] = { ...d.metadata[STATS], hp };
      if (typeof maxHp === "number") d.metadata[STATS].maxHp = maxHp;
      name = d.name;
      stats = d.metadata[STATS];
    }
  });
  // Keep the "Name hp/max" label in step, if this token has one.
  const [label] = await sceneItems.getItems([labelId(id)]);
  if (label) {
    await sceneItems.updateItems([label.id], (drafts) => {
      for (const d of drafts) d.text.plainText = hpText(name, stats);
    });
  }
}

// ---- Who controls a token -------------------------------------------------------
// With the room's Character permission set to "Owner Only", a player can move
// only the tokens whose createdUserId is their own user id.

/** Everyone in the room except this GM session. */
export async function players() {
  const party = await OBR.party.getPlayers();
  return party.map((p) => ({ id: p.id, name: p.name, role: p.role }));
}

/** Make a player, given by id or exact name, the owner of a token. */
export async function assign(ref, player) {
  const wanted = String(player ?? "").toLowerCase();
  const found = (await players()).filter(
    (p) => p.role === "PLAYER" && (p.id === player || p.name.toLowerCase() === wanted),
  );
  const ids = new Set(found.map((p) => p.id));
  if (ids.size !== 1) throw new Error(`${ids.size} players called ${player} in the room`);
  const item = await resolveItem(ref);
  await sceneItems.updateItems([item.id], (drafts) => {
    for (const d of drafts) d.createdUserId = found[0].id;
  });
  const [after] = await sceneItems.getItems([item.id]);
  return { name: after.name, owner: found[0].name, applied: after.createdUserId === found[0].id };
}

// ---- Initiative ---------------------------------------------------------------

const combatants = () =>
  sceneItems.getItems((i) => Boolean(i.metadata[STATS]) && i.layer === "CHARACTER");

async function writeInitiative(updates) {
  // updates: Map<itemId, {count, active}>
  await sceneItems.updateItems([...updates.keys()], (drafts) => {
    for (const d of drafts) {
      const u = updates.get(d.id);
      d.metadata[INIT] = u;
      d.metadata[OBR_TRACKER] = { count: String(u.count), active: u.active };
    }
  });
}

/** Put a count somebody rolled themselves on one token. */
export const setInitiative = (id, count, active = false) =>
  writeInitiative(new Map([[id, { count, active }]]));

/**
 * Roll d20 + initiativeMod for every combatant; a group shares one roll.
 * `monstersOnly` leaves the party's own rolls alone.
 */
export async function rollInitiative({ monstersOnly = false } = {}) {
  const groupRolls = {};
  const updates = new Map();
  const lines = [];
  for (const item of await combatants()) {
    const stats = item.metadata[STATS];
    if (monstersOnly && stats.kind === "pc") continue;
    const mod = stats.initiativeMod ?? 0;
    const roll = stats.group ? (groupRolls[stats.group] ??= d20()) : d20();
    updates.set(item.id, { count: roll + mod, active: false });
    lines.push(`${item.name}: ${roll} + ${mod} = ${roll + mod}`);
  }
  await writeInitiative(updates);
  return lines;
}

export async function order() {
  const items = await combatants();
  return items
    .filter((i) => i.metadata[INIT])
    .sort((a, b) => b.metadata[INIT].count - a.metadata[INIT].count);
}

export async function nextTurn() {
  const list = await order();
  if (list.length === 0) return null;
  const current = list.findIndex((i) => i.metadata[INIT].active);
  const next = list[(current + 1) % list.length];
  const updates = new Map(
    list.map((i) => [i.id, { count: i.metadata[INIT].count, active: i.id === next.id }]),
  );
  await writeInitiative(updates);
  return next;
}

// ---- State --------------------------------------------------------------------

function summarise(item) {
  const stats = item.metadata[STATS] ?? {};
  const init = item.metadata[INIT];
  return {
    id: item.id,
    name: item.name,
    type: item.type,
    layer: item.layer,
    position: { x: Math.round(item.position.x), y: Math.round(item.position.y) },
    hp: stats.hp ?? null,
    maxHp: stats.maxHp ?? null,
    ac: stats.ac ?? null,
    kind: stats.kind ?? null,
    initiative: init ? init.count : null,
    active: init ? init.active : false,
  };
}

/** The scene's tokens and the initiative order, for GET /agent/state. */
export async function sceneState() {
  if (!(await OBR.scene.isReady())) return { sceneReady: false, items: [], initiative: [] };
  const items = await sceneItems.getItems(
    (i) => !i.metadata[OWN] && ["MAP", "PROP", "MOUNT", "CHARACTER"].includes(i.layer),
  );
  const turns = await order();
  return {
    sceneReady: true,
    gridDpi: await sceneGrid.getDpi(),
    items: items.map(summarise),
    initiative: turns.map((i) => ({
      name: i.name,
      id: i.id,
      count: i.metadata[INIT].count,
      active: i.metadata[INIT].active,
    })),
  };
}

// ---- Dice results -------------------------------------------------------------

/**
 * Show a roll to the room: a label in the scene that every player sees, and
 * a notification for the GM. The label sits above `near` (a token) if given,
 * otherwise in the middle of the GM's view.
 */
export async function postRoll(text, near) {
  let position;
  if (near) {
    const item = await resolveItem(near);
    position = { x: item.position.x, y: item.position.y - 150 };
  } else {
    const [w, h] = [await viewport.getWidth(), await viewport.getHeight()];
    position = await viewport.inverseTransformPoint({ x: w / 2, y: h / 3 });
  }
  const [existing] = await sceneItems.getItems([ROLL_LABEL_ID]);
  if (existing) {
    await sceneItems.updateItems([ROLL_LABEL_ID], (drafts) => {
      for (const d of drafts) {
        d.text.plainText = text;
        d.position = position;
      }
    });
  } else {
    const label = buildLabel()
      .id(ROLL_LABEL_ID)
      .name("Dice roll")
      .plainText(text)
      .position(position)
      .locked(true)
      .metadata({ [OWN]: true })
      .build();
    await sceneItems.addItems([label]);
  }
  await notification.show(text, "INFO");
}

// ---- Moving the party between scenes --------------------------------------------
// The SDK has no call to open or switch scenes. So the party's tokens are
// copied into room metadata (16 kB limit; six tokens fit), the GM opens the
// other scene in Owlbear, and "Place party" adds them at the arrival cells.

export async function saveParty() {
  const party = await sceneItems.getItems((i) => i.metadata[STATS]?.kind === "pc");
  await OBR.room.setMetadata({ [PARTY]: party });
  await sceneItems.deleteItems(party.map((i) => i.id));
  return party.length;
}

export async function placeParty(arrival = []) {
  const party = (await OBR.room.getMetadata())[PARTY] ?? [];
  const placed = party.map((item, i) => ({ ...item, position: arrival[i] ?? item.position }));
  await sceneItems.addItems(placed);
  await OBR.room.setMetadata({ [PARTY]: undefined });
  return placed.length;
}
