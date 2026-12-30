import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import * as rules from "./src/rules.js";

const sheets = JSON.parse(await readFile(new URL("./src/sheets.json", import.meta.url)));
const fighter = {
  name: "Test",
  level: 5,
  abilities: { str: 18, dex: 8, con: 16, int: 10, wis: 12, cha: 10 },
  saves: ["str", "con"],
  skills: { Athletics: 1, Perception: 2 },
};
const sword = { name: "Greatsword", kind: "attack", ability: "str", damage: "2d6", addMod: true, type: "slashing" };
/** Dice that come up in the order given. */
const fixed = (...values) => () => values.shift();

test("modifiers follow the ability scores and level", () => {
  assert.equal(rules.abilityMod(fighter, "dex"), -1);
  assert.equal(rules.proficiency(fighter), 3);
  assert.equal(rules.proficiency({ level: 4 }), 2);
  assert.equal(rules.saveMod(fighter, "con"), 6);
  assert.equal(rules.saveMod(fighter, "wis"), 1);
  assert.equal(rules.skillMod(fighter, "Athletics"), 7);
  assert.equal(rules.skillMod(fighter, "Perception"), 7);
  assert.equal(rules.attackMod(fighter, { ...sword, bonus: 1 }), 8);
  assert.equal(rules.saveDc(fighter, { ability: "wis" }), 12);
});

test("advantage keeps the higher die and disadvantage the lower", () => {
  assert.equal(rules.rollD20(2, "advantage", fixed(4, 15)).total, 17);
  assert.equal(rules.rollD20(2, "disadvantage", fixed(4, 15)).total, 6);
  assert.equal(rules.rollD20(2, "normal", fixed(4)).total, 6);
});

test("an attack rolls to hit and damage; a natural 20 doubles the dice only", () => {
  const plain = rules.rollAction(fighter, sword, "normal", fixed(10, 3, 4));
  assert.equal(plain.toHit, 17);
  assert.equal(plain.damage, 11);
  const crit = rules.rollAction(fighter, sword, "normal", fixed(20, 3, 4, 5, 6));
  assert.equal(crit.damage, 22);
  assert.match(crit.headline, /critical hit/);
});

test("a save action shows its DC and rolls only damage", () => {
  const roll = rules.rollAction(fighter, { name: "Fire", kind: "save", ability: "wis", save: "dex", damage: "2d6", type: "fire" }, "normal", fixed(2, 5));
  assert.equal(roll.headline, "DC 12 DEX save");
  assert.equal(roll.damageText, "7 fire damage");
});

test("damage text is checked", () => {
  assert.equal(rules.rollDamage("1d8 + 1d6", 2, { rand: fixed(5, 6) }).total, 13);
  for (const good of ["", "2d6", "d8", "1", "1d8+1d6+2"]) assert.ok(rules.validDamage(good), good);
  for (const bad of ["2d", "sword", "2d6-", "999d6"]) assert.ok(!rules.validDamage(bad), bad);
  assert.throws(() => rules.rollDamage("sword"));
});

test("randomDie covers every face and nothing else", () => {
  const seen = new Set(Array.from({ length: 2000 }, () => rules.randomDie(6)));
  assert.deepEqual([...seen].sort(), [1, 2, 3, 4, 5, 6]);
});

test("cleanSheet keeps numbers in range and drops what it does not know", () => {
  const clean = rules.cleanSheet({ ...fighter, level: "99", ac: "", junk: 1, actions: [{ ...sword, kind: "nonsense", damage: "oops" }] }, { ac: 17 });
  assert.equal(clean.level, 20);
  assert.equal(clean.ac, 17);
  assert.equal(clean.junk, undefined);
  assert.equal(clean.actions[0].kind, "attack");
  assert.equal(clean.actions[0].damage, "");
});

test("the six starting sheets are clean, and fit in Owlbear's 16 kB room store", () => {
  assert.equal(sheets.length, 6);
  for (const sheet of sheets) {
    assert.deepEqual(rules.cleanSheet(sheet), rules.cleanSheet(rules.cleanSheet(sheet)));
    for (const [i, action] of sheet.actions.entries()) {
      const clean = rules.cleanSheet(sheet).actions[i];
      for (const [key, value] of Object.entries(action)) assert.equal(clean[key], value, `${sheet.name}: ${action.name}: ${key}`);
      assert.ok(rules.rollAction(sheet, action).title);
    }
  }
  const stored = JSON.stringify(sheets.map((s) => rules.cleanSheet(s)));
  assert.ok(Buffer.byteLength(stored) < 14_000, `${Buffer.byteLength(stored)} bytes`);
});

test("a spell with nothing to roll shows its name and note", () => {
  const roll = rules.rollAction(sheets.at(-1), { name: "Catnap", kind: "other", ability: "cha", note: "Level 3" });
  assert.deepEqual([roll.title, roll.note, roll.headline, roll.damageText], ["Catnap", "Level 3", "", undefined]);
});

test("mergeActions keeps what a player has and adds only what is missing", () => {
  const mine = [{ name: "sleep ", damage: "9d9" }];
  assert.deepEqual(rules.mergeActions(mine, [{ name: "Sleep" }, { name: "Gust" }]), [mine[0], { name: "Gust" }]);
  assert.deepEqual(rules.mergeActions(mine, [{ name: "Sleep" }], true), [{ name: "Sleep" }]);
  const many = Array.from({ length: 31 }, (_, i) => ({ name: String(i) }));
  assert.throws(() => rules.mergeActions([], many));
});
