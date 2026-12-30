// Where the character sheets live, and what happens in the room when one is
// used. Every function here assumes OBR.onReady has fired.
//
// - sheets.json holds the starting numbers. A sheet somebody has edited is
//   stored in the room's metadata, one key per character, so it lasts between
//   scenes and two players saving at once do not overwrite each other. The
//   room holds 16 kB in all.
// - Hit points now, and the initiative count, stay on the character's token.
// - A player's choice of character is kept in their browser and announced in
//   their player metadata; the GM's background page then makes them the owner
//   of that token, so "Owner Only" lets them move it.

import OBR from "@owlbear-rodeo/sdk";
import defaults from "./sheets.json";
import { INIT, NS, STATS, sceneItems, setHp, setInitiative } from "./ops.js";
import { patient } from "./patient.js";
import { cleanSheet, initiativeMod, mergeActions, rollLine } from "./rules.js";
import { ROLL_CHANNEL } from "./channels.js";

const room = patient(OBR.room);
const CLAIM = `${NS}/claim`;
const LOG_KEY = `${NS}/rolls`;
const CHOICE_KEY = `${NS}/character`;
const LOG_LENGTH = 30;

export const CHARACTERS = defaults.map((s) => s.name);
const sheetKey = (name) => `${NS}/sheet/${name.toLowerCase().replace(/\s+/g, "-")}`;

// ---- Sheets -----------------------------------------------------------------------

function sheetFrom(metadata, name) {
  const base = defaults.find((s) => s.name === name);
  const saved = metadata[sheetKey(name)];
  return { ...cleanSheet(saved ?? base, base), name, edited: Boolean(saved) };
}

export const getSheet = async (name) => sheetFrom(await room.getMetadata(), name);

export const onSheetChange = (name, callback) =>
  OBR.room.onMetadataChange((metadata) => callback(sheetFrom(metadata, name)));

/** Save an edited sheet, and copy AC, maximum HP and initiative to the token. */
export async function saveSheet(sheet) {
  const body = cleanSheet(sheet);
  await room.setMetadata({ [sheetKey(sheet.name)]: body });
  await copyToToken(body);
}

/** Add attacks and spells the sheet lacks; `replace` also swaps those with the same name. */
export async function addActions(name, actions, replace = false) {
  if (!CHARACTERS.includes(name)) throw new Error(`no character called ${name}`);
  const sheet = await getSheet(name);
  const merged = mergeActions(sheet.actions, actions, replace);
  await saveSheet({ ...sheet, actions: merged });
  return { before: sheet.actions.map((a) => a.name), after: (await getSheet(name)).actions.map((a) => a.name) };
}

/** Throw away the edits and go back to sheets.json. */
export async function resetSheet(name) {
  await room.setMetadata({ [sheetKey(name)]: undefined });
  await copyToToken(await getSheet(name));
}

async function copyToToken(body) {
  const token = await getToken(body.name);
  if (!token) return;
  await sceneItems.updateItems([token.id], (drafts) => {
    for (const d of drafts) {
      d.metadata[STATS] = { ...d.metadata[STATS], ac: body.ac, initiativeMod: initiativeMod(body) };
    }
  });
  const stats = token.metadata[STATS];
  const full = stats.hp == null || stats.hp === stats.maxHp;
  await setHp(token.id, full ? body.maxHp : Math.min(stats.hp, body.maxHp), body.maxHp);
}

/** A bundle scene with the party's HP, AC and initiative taken from their sheets. */
export async function withSheetNumbers(scene) {
  const metadata = await room.getMetadata();
  const items = scene.items.map((item) => {
    const stats = item.metadata?.[STATS];
    if (stats?.kind !== "pc" || !CHARACTERS.includes(item.name)) return item;
    const sheet = sheetFrom(metadata, item.name);
    const numbers = { hp: sheet.maxHp, maxHp: sheet.maxHp, ac: sheet.ac, initiativeMod: initiativeMod(sheet) };
    return { ...item, metadata: { ...item.metadata, [STATS]: { ...stats, ...numbers } } };
  });
  return { ...scene, items };
}

// ---- Tokens -----------------------------------------------------------------------

const isPc = (item) => item.metadata[STATS]?.kind === "pc";

/** The character's token in the open scene, or null. */
export async function getToken(name) {
  if (!(await OBR.scene.isReady())) return null;
  const [token] = await sceneItems.getItems((i) => isPc(i) && i.name === name);
  return token ?? null;
}

/** Take damage (negative) or heal (positive); stays between 0 and the maximum. */
export async function changeHp(name, amount) {
  const token = await getToken(name);
  if (!token) throw new Error(`${name} has no token in this scene`);
  const { hp, maxHp } = token.metadata[STATS];
  const next = Math.max(0, Math.min(maxHp ?? Infinity, (hp ?? 0) + amount));
  await setHp(token.id, next);
  return next;
}

/** Put a rolled initiative on the token. False if there is no token to put it on. */
export async function recordInitiative(name, count) {
  const token = await getToken(name);
  if (!token) return false;
  await setInitiative(token.id, count, token.metadata[INIT]?.active ?? false);
  return true;
}

// ---- Who plays whom ------------------------------------------------------------------

export const myChoice = () => {
  const name = localStorage.getItem(CHOICE_KEY);
  return CHARACTERS.includes(name) ? name : null;
};

export async function announceChoice() {
  if ((await OBR.player.getRole()) === "PLAYER") {
    await OBR.player.setMetadata({ [CLAIM]: myChoice() ?? undefined });
  }
}

export async function choose(name) {
  localStorage.setItem(CHOICE_KEY, name);
  await announceChoice();
}

/**
 * GM only: give each claimed token to the player who claimed it. If two
 * players claim one character, whoever owns it now keeps it.
 */
export async function giveTokens() {
  if (!(await OBR.scene.isReady())) return;
  const claims = new Map();
  for (const p of await OBR.party.getPlayers()) {
    const name = p.metadata[CLAIM];
    if (p.role === "PLAYER" && name) claims.set(name, [...(claims.get(name) ?? []), p.id]);
  }
  if (claims.size === 0) return;
  const owners = new Map();
  for (const token of await sceneItems.getItems((i) => isPc(i) && claims.has(i.name))) {
    const ids = claims.get(token.name);
    if (!ids.includes(token.createdUserId)) owners.set(token.id, ids[0]);
  }
  if (owners.size === 0) return;
  await sceneItems.updateItems([...owners.keys()], (drafts) => {
    for (const d of drafts) d.createdUserId = owners.get(d.id);
  });
}

// ---- Rolls ------------------------------------------------------------------------------

/** Send a roll to everyone in the room, this browser included. */
export const shareRoll = (roll) =>
  OBR.broadcast.sendMessage(
    ROLL_CHANNEL,
    { ...roll, id: crypto.randomUUID(), playerId: OBR.player.id },
    { destination: "ALL" },
  );

export function rollLog() {
  try {
    return JSON.parse(localStorage.getItem(LOG_KEY)) ?? [];
  } catch {
    return [];
  }
}

/** Background page: keep the last rolls for the panel, and show other people's. */
export function listenForRolls() {
  return OBR.broadcast.onMessage(ROLL_CHANNEL, ({ data }) => {
    const roll = data;
    const log = rollLog();
    if (!log.some((r) => r.id === roll.id)) {
      localStorage.setItem(LOG_KEY, JSON.stringify([roll, ...log].slice(0, LOG_LENGTH)));
    }
    if (roll.playerId !== OBR.player.id) OBR.notification.show(rollLine(roll), "INFO");
  });
}

/** The panel hears about new rolls through the browser's storage event. */
export const onRollLog = (callback) =>
  window.addEventListener("storage", (event) => {
    if (event.key === LOG_KEY) callback(rollLog());
  });
