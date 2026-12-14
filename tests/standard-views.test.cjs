"use strict";

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { createContext, runInContext } = require("node:vm");

function runCoverage(fixture) {
  const fields = new Map();
  const getElementById = id => {
    if (!fields.has(id)) {
      fields.set(id, {
        value: "",
        add(option) { if (!this.value) this.value = option.value; },
        addEventListener() {},
        removeAttribute() {},
      });
    }
    return fields.get(id);
  };
  const context = createContext({
    document: { getElementById },
    Option: function (_label, value) { this.value = value; },
    app: { reference: getElementById("reference") },
    roles: ["front", "back", "left", "right", "expression-1"].map(id => [id]),
    cards: fixture,
    selectedAsset: card => card.adopted ? {} : undefined,
  });
  runInContext(readFileSync(join(__dirname, "..", "generation.js"), "utf8"), context);
  return JSON.parse(runInContext("JSON.stringify(standardViewCoverage())", context));
}

const adopt = (...ids) => ids.map(id => ({ id, adopted: true }));
const cardinal = ["front", "back", "left", "right"];
const diagonal = ["left-45-full", "right-45-full", "rear-left-45-full", "rear-right-45-full"];

test("Minato's four full-body views leave the four diagonal views missing", () => {
  const result = runCoverage(adopt(...cardinal));
  assert.equal(result.total, 8);
  assert.equal(result.selected, 4);
  assert.deepEqual(result.missing.map(slot => slot.id), diagonal);
});

test("expressions, alternate angles and unselected cards do not fill standard slots", () => {
  const sample = [
    ...adopt(...cardinal, "expression-1", "left-45-upper", "left-45-full-high", "left-45-full-third-left"),
    { id: "left-45-full", adopted: false },
  ];
  const result = runCoverage(sample);
  assert.equal(result.selected, 4);
  assert.deepEqual(result.missing.map(slot => slot.id), diagonal);
});

test("no selections leave eight views missing and eight standards leave none", () => {
  assert.equal(runCoverage([]).missing.length, 8);
  assert.deepEqual(runCoverage(adopt(...cardinal, ...diagonal)), {
    total: 8, selected: 8, missing: [],
  });
});
