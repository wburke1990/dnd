// D&D arithmetic for the character sheet: modifiers and dice, with no Owlbear
// calls, so Node can test it. Every bonus is worked out from the sheet's
// ability scores and level, so editing a score changes each roll that uses it.

export const ABILITIES = ["str", "dex", "con", "int", "wis", "cha"];

export const SKILLS = {
  Acrobatics: "dex",
  "Animal Handling": "wis",
  Arcana: "int",
  Athletics: "str",
  Deception: "cha",
  History: "int",
  Insight: "wis",
  Intimidation: "cha",
  Investigation: "int",
  Medicine: "wis",
  Nature: "int",
  Perception: "wis",
  Performance: "cha",
  Persuasion: "cha",
  Religion: "int",
  "Sleight of Hand": "dex",
  Stealth: "dex",
  Survival: "wis",
};

export const signed = (n) => (n < 0 ? `−${-n}` : `+${n}`);

export const abilityMod = (sheet, ability) => Math.floor(((sheet.abilities[ability] ?? 10) - 10) / 2);

export const proficiency = (sheet) => 2 + Math.floor((Math.max(1, sheet.level) - 1) / 4);

export const saveMod = (sheet, ability) =>
  abilityMod(sheet, ability) + (sheet.saves.includes(ability) ? proficiency(sheet) : 0);

/** sheet.skills[name] is 0, 1 (proficient) or 2 (expertise). */
export const skillMod = (sheet, skill) =>
  abilityMod(sheet, SKILLS[skill]) + (sheet.skills[skill] ?? 0) * proficiency(sheet);

export const initiativeMod = (sheet) => abilityMod(sheet, "dex") + (sheet.initiativeBonus ?? 0);

/** To-hit bonus of an attack. `bonus` is a magic weapon's plus or a fighting style. */
export const attackMod = (sheet, attack) =>
  abilityMod(sheet, attack.ability) + proficiency(sheet) + (attack.bonus ?? 0);

/** The DC a target rolls against for a "save" action. */
export const saveDc = (sheet, attack) => 8 + attackMod(sheet, attack);

export const damageMod = (sheet, attack) =>
  (attack.addMod ? abilityMod(sheet, attack.ability) : 0) + (attack.damageBonus ?? 0);

/** "2d6 + 4 slashing" */
export function damageText(sheet, attack) {
  const mod = damageMod(sheet, attack);
  const plus = mod === 0 ? "" : mod > 0 ? ` + ${mod}` : ` − ${-mod}`;
  return `${attack.damage || "0"}${attack.damage ? plus : ""} ${attack.type ?? ""}`.trim();
}

// ---- Dice -----------------------------------------------------------------------

/** Fair integer in [1, n]: draws again rather than favour the low numbers. */
export function randomDie(n) {
  const limit = Math.floor(2 ** 32 / n) * n;
  const box = new Uint32Array(1);
  do crypto.getRandomValues(box);
  while (box[0] >= limit);
  return 1 + (box[0] % n);
}

const DAMAGE = /^\d{0,2}d\d{1,3}(\s*\+\s*(\d{0,2}d\d{1,3}|\d{1,3}))*$|^\d{1,3}$/i;
export const validDamage = (text) => text === "" || DAMAGE.test(text.trim());

/** Roll "2d6 + 1d4 + 2" plus a flat modifier. A critical hit rolls each die twice. */
export function rollDamage(expr, mod = 0, { crit = false, rand = randomDie } = {}) {
  if (!validDamage(expr)) throw new Error(`cannot read the damage "${expr}"`);
  const dice = [];
  let flat = mod;
  for (const term of expr.split("+").map((t) => t.trim()).filter(Boolean)) {
    const m = /^(\d*)d(\d+)$/i.exec(term);
    if (!m) {
      flat += Number(term);
      continue;
    }
    const count = Number(m[1] || 1) * (crit ? 2 : 1);
    for (let i = 0; i < count; i++) dice.push(rand(Number(m[2])));
  }
  const total = Math.max(0, dice.reduce((a, b) => a + b, 0) + flat);
  const plus = flat === 0 ? "" : ` ${flat < 0 ? "−" : "+"} ${Math.abs(flat)}`;
  return { total, dice, detail: `${dice.join(" + ")}${plus}`.trim() };
}

/** Roll a d20 and a modifier. `mode` is "normal", "advantage" or "disadvantage". */
export function rollD20(mod, mode = "normal", rand = randomDie) {
  const dice = mode === "normal" ? [rand(20)] : [rand(20), rand(20)];
  const natural = mode === "disadvantage" ? Math.min(...dice) : Math.max(...dice);
  return { total: natural + mod, natural, dice, detail: `d20 (${dice.join(", ")}) ${signed(mod)}` };
}

/**
 * Use one of the sheet's actions. Kinds:
 *   attack - d20 to hit, with the damage rolled at the same time
 *   save   - the targets roll against a DC; only the damage is rolled here
 *   heal, damage - only the dice
 *   other  - nothing to roll; the room sees the name and note
 * Returns what the room is shown.
 */
export function rollAction(sheet, action, mode = "normal", rand = randomDie) {
  const result = { title: action.name, note: action.note ?? "" };
  let crit = false;
  if (action.kind === "attack") {
    const hit = rollD20(attackMod(sheet, action), mode, rand);
    crit = hit.natural === 20;
    result.headline = `${hit.total} to hit`;
    result.toHit = hit.total;
    result.natural = hit.natural;
    result.detail = hit.detail;
    if (crit) result.headline += ", critical hit";
    if (hit.natural === 1) result.headline += ", natural 1";
  } else if (action.kind === "save") {
    result.headline = `DC ${saveDc(sheet, action)} ${action.save.toUpperCase()} save`;
    result.dc = saveDc(sheet, action);
    result.detail = "";
  } else {
    result.headline = "";
    result.detail = "";
  }
  if (action.damage) {
    const damage = rollDamage(action.damage, damageMod(sheet, action), { crit, rand });
    result.damage = damage.total;
    const unit = action.kind === "heal" ? "healing" : `${action.type ?? ""} damage`.trim();
    result.damageText = `${damage.total} ${unit}`;
    result.detail = [result.detail, `dice ${damage.detail}`].filter(Boolean).join(", ");
  }
  return result;
}

/** One line for a notification or the roll log. */
export const rollLine = (roll) =>
  `${roll.who}: ${roll.title}: ${[roll.headline, roll.damageText].filter(Boolean).join(", ")}`;

// ---- Checking a sheet ---------------------------------------------------------------

const number = (value, fallback, low, high) => {
  const n = Math.round(Number(value));
  return value === "" || value == null || !Number.isFinite(n) ? fallback : Math.min(high, Math.max(low, n));
};
const text = (value, max) => String(value ?? "").slice(0, max);
const KINDS = ["attack", "save", "heal", "damage", "other"];
/** The most attacks and spells one sheet can hold. */
export const MAX_ACTIONS = 30;

/** A clean copy of a sheet: numbers in range, unknown keys gone, text cut short. */
export function cleanSheet(raw, base = raw) {
  const abilities = {};
  for (const a of ABILITIES) {
    abilities[a] = number(raw.abilities?.[a], base.abilities?.[a] ?? 10, 1, 30);
  }
  const skills = {};
  for (const s of Object.keys(SKILLS)) {
    const rank = number(raw.skills?.[s], 0, 0, 2);
    if (rank) skills[s] = rank;
  }
  return {
    name: text(raw.name, 40),
    className: text(raw.className, 60),
    level: number(raw.level, base.level ?? 1, 1, 20),
    ac: number(raw.ac, base.ac ?? 10, 1, 40),
    maxHp: number(raw.maxHp, base.maxHp ?? 1, 1, 999),
    speed: number(raw.speed, base.speed ?? 30, 0, 200),
    initiativeBonus: number(raw.initiativeBonus, 0, -10, 20),
    abilities,
    saves: ABILITIES.filter((a) => raw.saves?.includes(a)),
    skills,
    actions: (raw.actions ?? []).slice(0, MAX_ACTIONS).map((a) => ({
      name: text(a.name, 40) || "Attack",
      kind: KINDS.includes(a.kind) ? a.kind : "attack",
      ability: ABILITIES.includes(a.ability) ? a.ability : "str",
      bonus: number(a.bonus, 0, -10, 20),
      damage: validDamage(text(a.damage, 30)) ? text(a.damage, 30).trim() : "",
      addMod: Boolean(a.addMod),
      damageBonus: number(a.damageBonus, 0, -20, 50),
      type: text(a.type, 20),
      save: ABILITIES.includes(a.save) ? a.save : "dex",
      note: text(a.note, 90),
    })),
  };
}

/**
 * The actions a sheet has, then each new one whose name it lacks. With `replace`, a new
 * one takes the place of the one with its name. Throws rather than drop any.
 */
export function mergeActions(have, extra, replace = false) {
  const key = (a) => a.name.trim().toLowerCase();
  const names = new Set(have.map(key));
  const fresh = new Map(extra.map((a) => [key(a), a]));
  const kept = replace ? have.map((a) => fresh.get(key(a)) ?? a) : have;
  const merged = [...kept, ...extra.filter((a) => !names.has(key(a)))];
  if (merged.length > MAX_ACTIONS) throw new Error(`that makes ${merged.length}; a sheet holds ${MAX_ACTIONS}`);
  return merged;
}
