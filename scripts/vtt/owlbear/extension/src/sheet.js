// The character sheet panel: pick a character, press a button to roll with its
// modifiers, and edit the numbers. Sheets can hold text another player typed,
// so everything is added as text, never as HTML.

import OBR from "@owlbear-rodeo/sdk";
import * as rules from "./rules.js";
import * as store from "./sheet-store.js";
import { STATS } from "./ops.js";
import { errorText } from "./patient.js";

const app = document.getElementById("app");
const ABILITY_NAMES = {
  str: "Strength",
  dex: "Dexterity",
  con: "Constitution",
  int: "Intelligence",
  wis: "Wisdom",
  cha: "Charisma",
};
const KIND_NAMES = {
  attack: "Attack roll",
  save: "They save",
  heal: "Healing",
  damage: "Extra damage",
  other: "No roll",
};

let isGm = false;
let sheet = null;
let token = null;
let draft = null; // the copy being edited, or null
let mode = "normal";
let last = null; // {roll} or {error}
let stopSheet = () => {};

/** el("button", {class: "x", onclick: fn}, "text", child) */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("aria-")) node.setAttribute(key, value);
    else if (value !== undefined) node[key] = value;
  }
  node.append(...children.filter((c) => c != null && c !== false));
  return node;
}

const guard = (fn) => async (event) => {
  try {
    await fn(event);
  } catch (err) {
    last = { error: errorText(err) };
    render();
  }
};

// ---- Rolling ---------------------------------------------------------------------

async function finish(roll) {
  last = { roll: { ...roll, who: sheet.name, mode } };
  mode = "normal"; // advantage applies to one roll
  render();
  await store.shareRoll(last.roll);
}

const check = (title, mod) =>
  guard(async () => {
    const r = rules.rollD20(mod, mode);
    await finish({ title, headline: String(r.total), total: r.total, natural: r.natural, detail: r.detail });
  });

const act = (action) => guard(() => finish(rules.rollAction(sheet, action, mode)));

const initiative = guard(async () => {
  const r = rules.rollD20(rules.initiativeMod(sheet), mode);
  await finish({ title: "Initiative", headline: String(r.total), total: r.total, natural: r.natural, detail: r.detail });
  await store.recordInitiative(sheet.name, r.total);
});

const hit = (sign) =>
  guard(async () => {
    const amount = Math.abs(Math.round(Number(document.getElementById("amount").value)));
    if (!amount) return;
    await store.changeHp(sheet.name, sign * amount);
    await refreshToken();
  });

// ---- Playing view -------------------------------------------------------------------

function resultBox() {
  if (last?.error) return el("div", { class: "result error", role: "alert" }, last.error);
  const roll = last?.roll;
  if (!roll) return el("div", { class: "result" }, el("div", { class: "dim" }, "Press anything below to roll it. Everyone in the room sees the result."));
  return el(
    "div",
    { class: "result", "aria-live": "polite" },
    el("div", {}, roll.title, roll.mode !== "normal" ? ` with ${roll.mode}` : ""),
    el("div", { class: "big num" }, [roll.headline, roll.damageText].filter(Boolean).join(", ")),
    el("div", { class: "dim" }, roll.detail),
    roll.note ? el("div", { class: "dim" }, roll.note) : null,
  );
}

function modeRow() {
  const names = { disadvantage: "Disadvantage", normal: "Normal", advantage: "Advantage" };
  return el(
    "div",
    { class: "modes", role: "group", "aria-label": "Next d20 roll" },
    ...Object.entries(names).map(([key, name]) =>
      el(
        "button",
        {
          class: key === mode ? "on" : "",
          "aria-pressed": String(key === mode),
          onclick: () => {
            mode = key;
            render();
          },
        },
        name,
      ),
    ),
  );
}

function hpBlock() {
  const stats = token?.metadata[STATS];
  if (!stats) return el("p", { class: "dim" }, `${sheet.maxHp} hit points. ${sheet.name} has no token in this scene.`);
  const max = stats.maxHp ?? sheet.maxHp;
  const hp = stats.hp ?? max;
  const fill = el("div");
  fill.style.width = `${Math.round((100 * hp) / max)}%`;
  return el(
    "div",
    { class: "hp" },
    el("div", { class: "row" }, el("span", { class: "grow" }, "Hit points"), el("span", { class: "num" }, `${hp} of ${max}`)),
    el("div", { class: `bar${hp <= max / 4 ? " low" : ""}` }, fill),
    el(
      "div",
      { class: "row" },
      el("input", { id: "amount", type: "number", min: "1", placeholder: "0", "aria-label": "Amount" }),
      el("button", { class: "grow", onclick: hit(-1) }, "Take damage"),
      el("button", { class: "grow", onclick: hit(1) }, "Heal"),
    ),
  );
}

function actionButton(action) {
  const bonus = {
    attack: () => rules.signed(rules.attackMod(sheet, action)),
    save: () => `DC ${rules.saveDc(sheet, action)} ${action.save.toUpperCase()}`,
  }[action.kind]?.();
  return el(
    "button",
    { onclick: act(action) },
    el("div", { class: "row" }, el("span", {}, action.name), bonus ? el("span", { class: "num" }, bonus) : null),
    el(
      "div",
      { class: "dim" },
      [action.damage ? rules.damageText(sheet, action) : "", action.note].filter(Boolean).join(". "),
    ),
  );
}

const statButton = (name, title, mod) =>
  el("button", { onclick: check(title, mod), title }, el("span", {}, name), el("span", { class: "num" }, rules.signed(mod)));

function logBlock() {
  const rolls = store.rollLog();
  if (rolls.length === 0) return el("p", { class: "dim" }, "No rolls yet.");
  return el(
    "ul",
    { class: "log" },
    ...rolls.slice(0, 12).map((r) => el("li", {}, rules.rollLine(r), el("div", { class: "dim" }, r.detail))),
  );
}

function picker() {
  return el(
    "select",
    {
      "aria-label": "Character",
      onchange: guard(async (event) => {
        last = null;
        await store.choose(event.target.value);
        await open(event.target.value);
      }),
    },
    ...store.CHARACTERS.map((name) => el("option", { value: name, selected: name === sheet.name }, name)),
  );
}

function playView() {
  const abilities = Object.entries(ABILITY_NAMES);
  return [
    el(
      "header",
      { class: "row" },
      el("div", { class: "grow" }, picker(), el("div", { class: "dim" }, `Level ${sheet.level} ${sheet.className}`)),
      el(
        "button",
        {
          onclick: () => {
            draft = structuredClone(sheet);
            last = null;
            render();
          },
        },
        "Edit",
      ),
    ),
    resultBox(),
    modeRow(),
    sheet.edited ? null : el("p", { class: "dim" }, "Will's notes, brought up to level 5. Press Edit to correct anything."),
    el("h2", {}, "In a fight"),
    el(
      "div",
      { class: "stats" },
      el("button", { onclick: initiative }, el("span", {}, "Initiative"), el("span", { class: "num" }, rules.signed(rules.initiativeMod(sheet)))),
      el("div", {}, el("span", { class: "dim" }, "Armor Class"), el("span", { class: "num" }, String(sheet.ac))),
      el("div", {}, el("span", { class: "dim" }, "Speed"), el("span", { class: "num" }, `${sheet.speed} ft`)),
    ),
    hpBlock(),
    el("h2", {}, "Attacks and spells"),
    el("div", { class: "actions" }, ...sheet.actions.map(actionButton)),
    el("h2", {}, "Saving throws"),
    el("div", { class: "stats" }, ...abilities.map(([a, name]) => statButton(a.toUpperCase(), `${name} save`, rules.saveMod(sheet, a)))),
    el("h2", {}, "Ability checks"),
    el("div", { class: "stats" }, ...abilities.map(([a, name]) => statButton(a.toUpperCase(), `${name} check`, rules.abilityMod(sheet, a)))),
    el("h2", {}, "Skills"),
    el("div", { class: "two" }, ...Object.keys(rules.SKILLS).map((s) => statButton(s, s, rules.skillMod(sheet, s)))),
    el("h2", {}, "Recent rolls"),
    logBlock(),
  ];
}

// ---- Editing view --------------------------------------------------------------------

/** Labelled input bound to target[key]. */
function field(label, target, key, props = {}) {
  const input = el("input", {
    type: "number",
    value: target[key] ?? "",
    oninput: (event) => {
      target[key] = event.target.value;
    },
    ...props,
  });
  return el("label", { class: "field" }, label, input);
}

function choice(label, target, key, options, onchange = () => {}) {
  return el(
    "label",
    { class: "field" },
    label,
    el(
      "select",
      {
        onchange: (event) => {
          target[key] = event.target.value;
          onchange();
        },
      },
      ...Object.entries(options).map(([value, name]) =>
        el("option", { value, selected: String(target[key]) === value }, name),
      ),
    ),
  );
}

const tick = (label, checked, onchange) =>
  el("label", { class: "check" }, el("input", { type: "checkbox", checked, onchange: (e) => onchange(e.target.checked) }), label);

function actionEditor(action, index) {
  const text = { type: "text" };
  return el(
    "fieldset",
    {},
    el("div", { class: "row" }, el("div", { class: "grow" }, field("Name", action, "name", { ...text, maxLength: 40 }))),
    el(
      "div",
      { class: "grid3" },
      choice("Kind", action, "kind", KIND_NAMES, render),
      choice("Ability", action, "ability", ABILITY_NAMES),
      action.kind === "save"
        ? choice("Their save", action, "save", ABILITY_NAMES)
        : action.kind === "attack"
          ? field("Extra to hit", action, "bonus")
          : null,
      field("Dice", action, "damage", { ...text, placeholder: "2d6", maxLength: 30 }),
      field(action.kind === "heal" ? "Extra healing" : "Extra damage", action, "damageBonus"),
      action.kind === "heal" ? null : field("Damage type", action, "type", { ...text, maxLength: 20 }),
    ),
    field("Note", action, "note", { ...text, maxLength: 90 }),
    el(
      "div",
      { class: "row" },
      el("div", { class: "grow" }, tick("Add the ability modifier to the dice", action.addMod, (on) => (action.addMod = on))),
      el(
        "button",
        {
          onclick: () => {
            draft.actions.splice(index, 1);
            render();
          },
        },
        "Remove",
      ),
    ),
  );
}

const save = guard(async () => {
  const bad = draft.actions.find((a) => !rules.validDamage(a.damage));
  if (bad) throw new Error(`"${bad.damage}" on ${bad.name} is not dice. Write it like 2d6 or 1d8 + 1d6.`);
  await store.saveSheet(draft);
  draft = null;
  last = null;
  await open(sheet.name);
});

const reset = guard(async () => {
  await store.resetSheet(sheet.name);
  draft = null;
  last = null;
  await open(sheet.name);
});

function editView() {
  return [
    el("header", {}, el("strong", {}, `Edit ${draft.name}`)),
    el("div", { class: "grid3" }, field("Level", draft, "level"), field("Armor Class", draft, "ac"), field("Maximum HP", draft, "maxHp"), field("Speed", draft, "speed"), field("Extra initiative", draft, "initiativeBonus")),
    field("Class", draft, "className", { type: "text", maxLength: 60 }),
    el("h2", {}, "Ability scores"),
    el("div", { class: "grid3" }, ...Object.entries(ABILITY_NAMES).map(([a, name]) => field(name, draft.abilities, a))),
    el("h2", {}, "Proficient saves"),
    el(
      "div",
      { class: "two" },
      ...Object.entries(ABILITY_NAMES).map(([a, name]) =>
        tick(name, draft.saves.includes(a), (on) => {
          draft.saves = on ? [...draft.saves, a] : draft.saves.filter((s) => s !== a);
        }),
      ),
    ),
    el("h2", {}, "Skills"),
    el("div", { class: "two" }, ...Object.keys(rules.SKILLS).map((s) => choice(s, draft.skills, s, { 0: "Not proficient", 1: "Proficient", 2: "Expertise" }))),
    el("h2", {}, "Attacks and spells"),
    ...draft.actions.map(actionEditor),
    draft.actions.length < rules.MAX_ACTIONS
      ? el(
          "button",
          {
            onclick: () => {
              draft.actions.push({ name: "", kind: "attack", ability: "str", bonus: 0, damage: "", addMod: true, damageBonus: 0, type: "", save: "dex", note: "" });
              render();
            },
          },
          "Add an attack or spell",
        )
      : null,
    draft.edited ? el("p", {}, el("button", { onclick: reset }, "Undo all edits to this sheet")) : null,
    el(
      "div",
      { class: "foot" },
      last?.error ? resultBox() : null,
      el(
        "div",
        { class: "row" },
        el("button", { class: "grow primary", onclick: save }, "Save"),
        el(
          "button",
          {
            class: "grow",
            onclick: () => {
              draft = null;
              last = null;
              render();
            },
          },
          "Cancel",
        ),
      ),
    ),
  ];
}

// ---- Choosing a character ---------------------------------------------------------------

const chooseView = () => [
  el("header", {}, el("strong", {}, "Which character is yours?")),
  el(
    "div",
    { class: "actions" },
    ...store.CHARACTERS.map((name) =>
      el(
        "button",
        {
          onclick: guard(async () => {
            await store.choose(name);
            await open(name);
          }),
        },
        name,
      ),
    ),
  ),
];

let shown = null; // which view is on screen

function render() {
  const next = draft ? "edit" : sheet ? "play" : "choose";
  const sameView = next === shown;
  shown = next;
  const amount = document.getElementById("amount")?.value ?? "";
  const top = document.documentElement.scrollTop;
  const view = draft ? editView() : sheet ? playView() : chooseView();
  // Rebuilding the panel drops keyboard focus, so put it back on the same control.
  const controls = () => [...app.querySelectorAll("button, input, select")];
  const focused = controls().indexOf(document.activeElement);
  app.replaceChildren(...view.filter(Boolean));
  const input = document.getElementById("amount");
  if (input) input.value = amount;
  if (sameView && focused >= 0) controls()[focused]?.focus({ preventScroll: true });
  document.documentElement.scrollTop = sameView ? top : 0;
}

/** Tokens move all the time in a fight; only redraw when this one's numbers change. */
async function refreshToken() {
  const before = JSON.stringify(token?.metadata[STATS] ?? null);
  token = sheet ? await store.getToken(sheet.name) : null;
  if (!draft && JSON.stringify(token?.metadata[STATS] ?? null) !== before) render();
}

async function open(name) {
  stopSheet();
  sheet = await store.getSheet(name);
  stopSheet = store.onSheetChange(name, (next) => {
    sheet = next;
    if (!draft) render();
  });
  await refreshToken();
  render();
}

OBR.onReady(
  guard(async () => {
    isGm = (await OBR.player.getRole()) === "GM";
    const name = store.myChoice() ?? (isGm ? store.CHARACTERS[0] : null);
    if (name) await open(name);
    else render();
    OBR.scene.items.onChange(guard(refreshToken));
    OBR.scene.onReadyChange(guard(refreshToken));
    store.onRollLog(() => {
      if (!draft && sheet) render();
    });
  }),
);
