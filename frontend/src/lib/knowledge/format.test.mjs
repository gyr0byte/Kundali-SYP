import assert from "node:assert/strict";
import test from "node:test";
import {
  formatKnowledgeTopic,
  formatMetadataKey,
  formatMetadataValue,
  splitMetadataEntries,
} from "./format.ts";

test("translates human-readable metadata keys and astrological values in Nepali while keeping canonical identifiers intact", () => {
  assert.equal(formatMetadataKey("chapter", "en"), "Chapter");
  assert.equal(formatMetadataKey("chapter", "ne"), "अध्याय");
  assert.equal(formatMetadataKey("page", "ne"), "पृष्ठ");
  assert.equal(formatMetadataKey("verse", "ne"), "श्लोक");
  assert.equal(formatMetadataKey("planet", "ne"), "ग्रह");
  assert.equal(formatMetadataKey("house", "ne"), "भाव");
  assert.equal(formatMetadataKey("topic", "ne"), "विषय");

  assert.equal(formatKnowledgeTopic("planet_in_house", "en"), "Planet in house");
  assert.equal(formatKnowledgeTopic("planet_in_house", "ne"), "भावमा ग्रह");
  assert.equal(formatMetadataValue("planet", "Moon", "ne"), "चन्द्र");
  assert.equal(formatMetadataValue("house", 5, "ne"), "५");
  assert.equal(formatMetadataValue("canvas", "p044", "ne"), "p044");
});

test("separates SHA-256 technical metadata into technical bucket without dropping locator fields", () => {
  const { readable, technical } = splitMetadataEntries(
    {
      chapter: 12,
      page: 44,
      canvas: "p044",
      verse: 5,
      image_sha256: "a".repeat(64),
    },
    "ne",
  );

  assert.deepEqual(
    readable.map((e) => [e.label, e.value]),
    [
      ["अध्याय", "१२"],
      ["पृष्ठ", "४४"],
      ["पृष्ठ छवि", "p044"],
      ["श्लोक", "५"],
    ],
  );
  assert.deepEqual(
    technical.map((e) => [e.label, e.value]),
    [["छवि SHA-256", "a".repeat(64)]],
  );
});
