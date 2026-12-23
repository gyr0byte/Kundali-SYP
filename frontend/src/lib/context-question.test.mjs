import assert from "node:assert/strict";
import { test } from "node:test";
import { chartSelection, resolveQuestion } from "./context-question.ts";

const division = { kind: "division", id: "owned", division: "d9" };
const formation = { kind: "formation", id: "owned", rule: "gajakesari" };
const milan = { kind: "milan", roles: {} };
const day = { kind: "day", day: {} };
const event = { kind: "event", event: { body: "jupiter", event_type: "station_retro" } };

test("explicit divisions retain the selected snapshot and only a unique prior subject", () => {
  for (const n of [2, 3, 7, 9, 10, 12]) {
    const q = "D" + n + " ma Chandra kun ghar ma cha?";
    const s = chartSelection(q, division.id);
    assert.deepEqual(s, { ...division, division: "d" + n });
    assert.deepEqual(resolveQuestion(s, q).topics, ["moon"]);
  }
  assert.deepEqual(resolveQuestion(division, "No, D12 please", ["mars"]),
    { selection: { ...division, division: "d12" }, topics: ["mars"] });
  assert.deepEqual(resolveQuestion(division, "D९ मा सूर्य र Moon?").topics, ["sun", "moon"]);
  assert.deepEqual(resolveQuestion(division, "अनि गुरु?").topics, ["jupiter"]);
  assert.deepEqual(resolveQuestion(division, "D2 or D9 Moon?").choices, ["D2 moon", "D9 moon"]);
  assert.equal(resolveQuestion(division, "house?", ["mars", "moon"]).issue, "choose");
  for (const question of ["D1 Moon", "D60 moon", "D9 or D10?", "natal Jupiter", "another profile", "Saturn prediction"])
    assert.ok(resolveQuestion(division, question, ["moon"]).issue);
  for (const question of ["Where is my Moon?", "My current Dasha?", "Nakshatra and pada?", "D60", "D1 Mars"])
    assert.equal(chartSelection(question, "owned"), undefined);
});

test("formation selection, follow-ups, corrections and unsupported rules", () => {
  for (const [question, expected] of [
    ["बुधादित्य योग", "budhaditya"], ["गजकेसरी योग", "gajakesari"], ["Ruchaka", "ruchaka"],
    ["Bhadra", "bhadra"], ["Hamsa", "hamsa"], ["Malavya", "malavya"], ["Shasha", "shasha"],
    ["Chandra Mangala", "chandra_mangala"], ["Manglik ko rule?", "manglik"], ["माङ्गलिक जाँच", "manglik"],
  ]) assert.deepEqual(resolveQuestion(formation, question).topics, [expected]);
  assert.deepEqual(resolveQuestion(formation, "किन?", ["ruchaka"]).topics, ["ruchaka"]);
  assert.ok(resolveQuestion(formation, "Is Raja Yoga present?").issue);
  assert.equal(resolveQuestion(formation, "Should I marry?").issue, "unsupported");
});

test("Milan questions refer to ordered roles and never infer a relationship decision", () => {
  for (const [i, name] of ["वर्ण", "वश्य", "तारा", "योनि", "ग्रह मैत्री", "गण", "भकूट", "नाडी"].entries()) {
    const key = ["varna", "vashya", "tara", "yoni", "graha_maitri", "gana", "bhakoot", "nadi"][i];
    assert.deepEqual(resolveQuestion(milan, name + " kati?").topics, [key]);
  }
  assert.deepEqual(resolveQuestion(milan, "Highest and lowest scores").topics, ["shares"]);
  assert.deepEqual(resolveQuestion(milan, "जम्मा अङ्क").topics, ["total"]);
  for (const q of ["swap bride and groom", "bihe garne?", "विवाह", "predict marriage"])
    assert.ok(resolveQuestion(milan, q).issue);
});

test("selected dates, event type and body stay bound", () => {
  assert.deepEqual(resolveQuestion(day, "तिथि र nakshatra?").topics, ["tithi", "nakshatra"]);
  assert.deepEqual(resolveQuestion(day, "सूर्योदय र सूर्यास्त").topics, ["sun"]);
  assert.deepEqual(resolveQuestion(day, "Transitions").topics, ["changes"]);
  assert.equal(resolveQuestion(day, "Transits").issue, "scope");
  assert.deepEqual(resolveQuestion(day, "अङ्ग परिवर्तन").topics, ["changes"]);
  assert.deepEqual(resolveQuestion(event, "गोचर कहिले हुन्छ?").topics, ["event"]);
  assert.deepEqual(resolveQuestion(event, "Natal house overlay").topics, ["overlay"]);
  for (const q of ["Moon transit", "Jupiter ingress", "2026-12-14", "भोलि", "Saturn station"]) {
    assert.equal(resolveQuestion(event, q).issue, "scope");
  }
});
