// Nila pilot loader: the popover. Buttons for the GM, plus a log panel that
// also shows what the background page's agent bridge did.
//
// It reads the bundle written by `python -m vtt.owlbear.bundle`, adds the
// scene's map and tokens to the open scene, and runs initiative using the
// stats stored in each token's metadata. See ../README.md.

import OBR from "@owlbear-rodeo/sdk";
import * as ops from "./ops.js";
import { startBridge, stopBridge } from "./bridge.js";
import { withSheetNumbers } from "./sheet-store.js";

let bundle = null;
const $ = (id) => document.getElementById(id);
const log = (text) => {
  $("log").textContent = `${text}\n${$("log").textContent}`;
};
const guard = (fn) => async (event) => {
  try {
    await fn(event);
  } catch (err) {
    log(`error: ${err?.message ?? err}`);
  }
};

$("bundle").addEventListener(
  "change",
  guard(async (event) => {
    const file = event.target.files[0];
    bundle = JSON.parse(await file.text());
    $("scene").innerHTML = bundle.scenes
      .map((s, i) => `<option value="${i}">${s.name}</option>`)
      .join("");
    log(`bundle loaded: ${bundle.scenes.length} scenes, ${bundle.missing.length} gaps`);
  }),
);

$("load").addEventListener(
  "click",
  guard(async () => {
    if (!bundle) return log("pick the bundle file first");
    const scene = bundle.scenes[Number($("scene").value)];
    const report = await ops.loadScene(await withSheetNumbers(scene), { pick: true });
    await OBR.scene.fog.setFilled(scene.fog.filled);
    log(`added ${report.itemCount} items in ${report.ms} ms; skipped ${report.skipped.length}`);
  }),
);

$("roll").addEventListener(
  "click",
  guard(async () => {
    for (const line of await ops.rollInitiative()) log(line);
  }),
);

$("next").addEventListener(
  "click",
  guard(async () => log(`turn: ${(await ops.nextTurn())?.name ?? "none"}`)),
);

// One scripted round: each satyr rides two cells toward the first PC, shoots
// for 6 (the run sheet's shortbow damage), and rides back. PC turns are only
// logged.
$("round").addEventListener(
  "click",
  guard(async () => {
    const list = await ops.order();
    if (list.length === 0) return log("roll initiative first");
    const pcs = list.filter((i) => i.metadata[ops.STATS].kind === "pc");
    const cell = await OBR.scene.grid.getDpi();
    for (let turn = 0; turn < list.length; turn++) {
      const actor = await ops.nextTurn();
      log(`turn: ${actor.name}`);
      if (actor.metadata[ops.STATS].kind === "monster" && pcs.length > 0) {
        const target = pcs[0];
        const dx = Math.sign(target.position.x - actor.position.x) * 2 * cell;
        const dy = Math.sign(target.position.y - actor.position.y) * 2 * cell;
        await ops.moveBy(actor.id, dx, dy);
        const [fresh] = await OBR.scene.items.getItems([target.id]);
        const hp = fresh.metadata[ops.STATS].hp;
        if (hp != null) await ops.setHp(target.id, hp - 6);
        log(`${actor.name} shoots ${target.name} for 6`);
        await ops.moveBy(actor.id, -dx, -dy);
      }
    }
    log("round done");
  }),
);

$("saveParty").addEventListener(
  "click",
  guard(async () => {
    const n = await ops.saveParty();
    log(`party of ${n} saved; open the next scene and press Place party`);
  }),
);

$("placeParty").addEventListener(
  "click",
  guard(async () => {
    const scene = bundle?.scenes[Number($("scene").value)];
    const n = await ops.placeParty(scene?.partyArrival ?? []);
    log(`placed ${n} party tokens`);
  }),
);

// The background page normally runs the agent bridge. The popover runs one
// too, as a fallback; the dev server only sends commands to the popover when
// no background page is connected.
$("bridge").addEventListener("change", (event) => {
  if (event.target.checked) startBridge({ kind: "popover", log });
  else stopBridge();
});

OBR.onReady(async () => {
  if ((await OBR.player.getRole()) !== "GM") {
    document.body.textContent = "The pilot loader is for the GM.";
    return;
  }
  OBR.broadcast.onMessage(ops.LOG_CHANNEL, (event) => log(`bg: ${event.data}`));
  if ($("bridge").checked) startBridge({ kind: "popover", log });
});
