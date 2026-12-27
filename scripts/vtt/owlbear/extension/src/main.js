// Nila pilot loader: a draft Owlbear Rodeo extension. Not installed or run yet.
//
// It reads the bundle written by `python -m vtt.owlbear.bundle`, adds the
// scene's map and tokens to the open scene, and runs initiative using the
// stats stored in each token's metadata. See ../README.md for phase 2.
//
// SDK calls used here were checked against the SDK source on GitHub
// (owlbear-rodeo/sdk, src/api and src/builders) in Dec 2026. The exact export
// names buildImage/buildShape are still to be confirmed in phase 2.

import OBR, { buildImage, buildShape } from "@owlbear-rodeo/sdk";
import { startBridge, stopBridge } from "./bridge.js";

const NS = "nila.dnd.pilot";
const STATS = `${NS}/stats`;
const INIT = `${NS}/initiative`;
// Owlbear's own Initiative Tracker stores {count, active} under this key on
// each item, so our order should also show in that tracker. Phase 2 confirms.
const OBR_TRACKER = "rodeo.owlbear.initiative-tracker/metadata";
const PARTY = `${NS}/party`;

let bundle = null;
const $ = (id) => document.getElementById(id);
const log = (text) => {
  $("log").textContent = `${text}\n${$("log").textContent}`;
};
const d20 = () => 1 + Math.floor(Math.random() * 20);

// ---- Loading ---------------------------------------------------------------

$("bundle").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  bundle = JSON.parse(await file.text());
  $("scene").innerHTML = bundle.scenes
    .map((s, i) => `<option value="${i}">${s.name}</option>`)
    .join("");
  log(`bundle loaded: ${bundle.scenes.length} scenes, ${bundle.missing.length} gaps`);
});

const fileStem = (path) => path.split("/").pop().replace(/\.[^.]+$/, "");

// Owlbear cannot read files from disk. The GM uploads the bundle's images to
// Owlbear first; here they pick them, and we match each by file name.
async function pickUploadedImages(scene) {
  const wanted = scene.items.filter((i) => i.type === "IMAGE");
  if (wanted.length === 0) return new Map();
  const picked = await OBR.assets.downloadImages(true, "", "CHARACTER");
  const byName = new Map(picked.map((p) => [p.name, p]));
  const found = new Map();
  for (const item of wanted) {
    const hit = byName.get(fileStem(item.image.local_path)) ?? byName.get(item.name);
    if (hit) found.set(item.id, hit);
    else log(`no uploaded image for ${item.name} (${item.image.local_path})`);
  }
  return found;
}

function toItem(spec, uploaded) {
  if (spec.type === "IMAGE" && uploaded) {
    // Keep the uploaded image's URL and size, and rescale the bundle's grid
    // in case Owlbear resized the image on upload.
    const image = { ...uploaded.image };
    const scale = image.width / spec.image.width;
    const grid = {
      dpi: spec.grid.dpi * scale,
      offset: { x: spec.grid.offset.x * scale, y: spec.grid.offset.y * scale },
    };
    return buildImage(image, grid)
      .id(spec.id)
      .name(spec.name)
      .layer(spec.layer)
      .position(spec.position)
      .locked(spec.locked)
      .metadata(spec.metadata)
      .build();
  }
  // No image: a labelled circle.
  return buildShape()
    .id(spec.id)
    .shapeType("CIRCLE")
    .width(spec.width ?? 150)
    .height(spec.height ?? 150)
    .fillColor(spec.style?.fillColor ?? "#555555")
    .strokeColor("#ffffff")
    .strokeWidth(5)
    .name(spec.name)
    .layer(spec.layer)
    .position(spec.position)
    .metadata(spec.metadata)
    .build();
}

$("load").addEventListener("click", async () => {
  if (!bundle) return log("pick the bundle file first");
  const scene = bundle.scenes[Number($("scene").value)];
  const uploaded = await pickUploadedImages(scene);
  const items = scene.items.map((spec) => toItem(spec, uploaded.get(spec.id)));
  await OBR.scene.grid.setType(scene.grid.type);
  await OBR.scene.grid.setScale(scene.grid.scale);
  await OBR.scene.fog.setFilled(scene.fog.filled);
  const started = performance.now();
  await OBR.scene.items.addItems(items);
  log(`added ${items.length} items in ${Math.round(performance.now() - started)} ms`);
});

// ---- Initiative --------------------------------------------------------------

const combatants = () =>
  OBR.scene.items.getItems((i) => Boolean(i.metadata[STATS]) && i.layer === "CHARACTER");

async function writeInitiative(updates) {
  // updates: Map<itemId, {count, active}>
  await OBR.scene.items.updateItems([...updates.keys()], (drafts) => {
    for (const d of drafts) {
      const u = updates.get(d.id);
      d.metadata[INIT] = u;
      d.metadata[OBR_TRACKER] = { count: String(u.count), active: u.active };
    }
  });
}

$("roll").addEventListener("click", async () => {
  const groupRolls = {};
  const updates = new Map();
  for (const item of await combatants()) {
    const stats = item.metadata[STATS];
    const mod = stats.initiativeMod ?? 0;
    // A group (the satyrs) rolls once and shares the result.
    const roll = stats.group ? (groupRolls[stats.group] ??= d20()) : d20();
    updates.set(item.id, { count: roll + mod, active: false });
    log(`${item.name}: ${roll} + ${mod} = ${roll + mod}`);
  }
  await writeInitiative(updates);
});

async function order() {
  const items = await combatants();
  return items
    .filter((i) => i.metadata[INIT])
    .sort((a, b) => b.metadata[INIT].count - a.metadata[INIT].count);
}

async function nextTurn() {
  const list = await order();
  if (list.length === 0) return null;
  const current = list.findIndex((i) => i.metadata[INIT].active);
  const next = list[(current + 1) % list.length];
  const updates = new Map(
    list.map((i) => [i.id, { count: i.metadata[INIT].count, active: i.id === next.id }]),
  );
  await writeInitiative(updates);
  log(`turn: ${next.name}`);
  return next;
}
$("next").addEventListener("click", nextTurn);

// ---- One scripted round -----------------------------------------------------
// Each satyr rides two cells toward the first PC, shoots for 6 (the run
// sheet's shortbow damage), and rides back. PC turns are only logged.

async function moveBy(id, dx, dy) {
  await OBR.scene.items.updateItems([id], (drafts) => {
    for (const d of drafts) {
      d.position = { x: d.position.x + dx, y: d.position.y + dy };
    }
  });
}

async function setHp(id, hp) {
  await OBR.scene.items.updateItems([id], (drafts) => {
    for (const d of drafts) d.metadata[STATS] = { ...d.metadata[STATS], hp };
  });
}

$("round").addEventListener("click", async () => {
  const list = await order();
  if (list.length === 0) return log("roll initiative first");
  const pcs = list.filter((i) => i.metadata[STATS].kind === "pc");
  const cell = await OBR.scene.grid.getDpi();
  for (let turn = 0; turn < list.length; turn++) {
    const actor = await nextTurn();
    const stats = actor.metadata[STATS];
    if (stats.kind === "monster" && pcs.length > 0) {
      const target = pcs[0];
      const dx = Math.sign(target.position.x - actor.position.x) * 2 * cell;
      const dy = Math.sign(target.position.y - actor.position.y) * 2 * cell;
      await moveBy(actor.id, dx, dy);
      const [fresh] = await OBR.scene.items.getItems([target.id]);
      const hp = fresh.metadata[STATS].hp;
      if (hp != null) await setHp(target.id, hp - 6);
      log(`${actor.name} shoots ${target.name} for 6`);
      await moveBy(actor.id, -dx, -dy);
    }
  }
  log("round done");
});

// ---- Moving the party between scenes ------------------------------------------
// The SDK has no call to open or switch scenes. So the party's tokens are
// copied into room metadata (16 kB limit; six tokens fit), the GM opens the
// other scene in Owlbear, and "Place party" adds them at the arrival cells.

$("saveParty").addEventListener("click", async () => {
  const party = await OBR.scene.items.getItems((i) => i.metadata[STATS]?.kind === "pc");
  await OBR.room.setMetadata({ [PARTY]: party });
  await OBR.scene.items.deleteItems(party.map((i) => i.id));
  log(`party of ${party.length} saved; open the next scene and press Place party`);
});

$("placeParty").addEventListener("click", async () => {
  const party = (await OBR.room.getMetadata())[PARTY] ?? [];
  const scene = bundle?.scenes[Number($("scene").value)];
  const arrival = scene?.partyArrival ?? [];
  const placed = party.map((item, i) => ({ ...item, position: arrival[i] ?? item.position }));
  await OBR.scene.items.addItems(placed);
  await OBR.room.setMetadata({ [PARTY]: undefined });
  log(`placed ${placed.length} party tokens`);
});

// ---- Outside commands (phase 2 only) -----------------------------------------

$("bridge").addEventListener("change", (event) => {
  if (event.target.checked) startBridge({ setHp, moveBy, nextTurn, log });
  else stopBridge();
});

OBR.onReady(async () => {
  if ((await OBR.player.getRole()) !== "GM") {
    document.body.textContent = "The pilot loader is for the GM.";
  }
});
