/**
 * The Materials checklist's search, orderings and quick picks over part of a
 * list — the rules the dialog's toolbar is built on.
 */
import { describe, expect, it } from "vitest";

import type { MaterialOption } from "@/lib/studyGuide/types";

import {
  DEFAULT_SORT,
  DEFAULT_VIEW,
  deselect,
  isNarrowed,
  searchMaterials,
  selectAlso,
  shownMaterials,
  sortMaterials,
  type MaterialView,
} from "./materialsModel";
import { MAX_MATERIALS } from "./newGuideModel";

const doc = (id: string, file_name: string, category: string, created_at: string): MaterialOption =>
  ({ id, file_name, category, created_at });

/** A class's term, as the backend lists it: oldest first. */
const CLASS: MaterialOption[] = [
  doc("d1", "CS330-F26-Lec2-sorting.pdf", "slides", "2026-09-04T00:00:00Z"),
  doc("d2", "CS330-F26-Lec10-greedy.pdf", "lecture_notes", "2026-09-18T00:00:00Z"),
  doc("d3", "Discussion 3 — amortised.pdf", "section", "2026-10-02T00:00:00Z"),
  doc("d4", "CS330-F26-Lec19-seqalign.pdf", "slides", "2026-11-06T00:00:00Z"),
];

const ids = (materials: MaterialOption[]) => materials.map(material => material.id);
const view = (over: Partial<MaterialView> = {}): MaterialView => ({ ...DEFAULT_VIEW, ...over });

describe("searching a class's materials", () => {
  it("has no opinion on an empty query", () => {
    expect(searchMaterials(CLASS, "   ")).toEqual(CLASS);
  });

  it("finds a lecture by its number, through the dashes in the file name", () => {
    expect(ids(searchMaterials(CLASS, "lec19"))).toEqual(["d4"]);
  });

  it("takes the words in any order, and any part of one", () => {
    expect(ids(searchMaterials(CLASS, "seq cs330"))).toEqual(["d4"]);
    expect(ids(searchMaterials(CLASS, "greed"))).toEqual(["d2"]);
  });

  it("ignores case, and the punctuation on either side", () => {
    expect(ids(searchMaterials(CLASS, "AMORTISED"))).toEqual(["d3"]);
    expect(ids(searchMaterials(CLASS, "discussion-3"))).toEqual(["d3"]);
  });

  it("searches the type as well as the name", () => {
    expect(ids(searchMaterials(CLASS, "lecture notes"))).toEqual(["d2"]);
  });

  it("finds nothing when one of the words is nowhere", () => {
    expect(searchMaterials(CLASS, "lec19 greedy")).toEqual([]);
  });
});

describe("ordering them", () => {
  it("opens in the class's own order: oldest first, the way the lectures were given", () => {
    expect(DEFAULT_SORT).toBe("oldest");
    expect(sortMaterials(CLASS, "oldest")).toBe(CLASS);
  });

  it("puts the newest first by turning that order round, not by re-reading the dates", () => {
    const sameDay = CLASS.map(material => ({ ...material, created_at: "2026-09-04T00:00:00Z" }));
    expect(ids(sortMaterials(CLASS, "recent"))).toEqual(["d4", "d3", "d2", "d1"]);
    expect(ids(sortMaterials(sameDay, "recent"))).toEqual(["d4", "d3", "d2", "d1"]);
  });

  it("reads a number in a name as a number, so Lec2 comes before Lec10", () => {
    expect(ids(sortMaterials(CLASS, "name"))).toEqual(["d1", "d2", "d4", "d3"]);
    expect(ids(sortMaterials(CLASS, "name_desc"))).toEqual(["d3", "d4", "d2", "d1"]);
  });

  it("groups by type, and by name inside a type", () => {
    expect(ids(sortMaterials(CLASS, "type"))).toEqual(["d2", "d3", "d1", "d4"]);
  });

  it("leaves the list it was given alone", () => {
    const before = [...CLASS];
    for (const sort of ["recent", "name", "name_desc", "type"] as const) sortMaterials(CLASS, sort);
    expect(CLASS).toEqual(before);
  });

  it("settles a tie on the class's own order, so the list never shuffles between renders", () => {
    const same = [doc("b", "Same.pdf", "slides", "2026-09-01"), doc("a", "Same.pdf", "slides", "2026-09-01")];
    expect(ids(sortMaterials(same, "name"))).toEqual(["b", "a"]);
    expect(ids(sortMaterials(same, "type"))).toEqual(["b", "a"]);
  });
});

describe("what the checklist shows", () => {
  it("is the whole list, in the class's order, until something narrows it", () => {
    expect(isNarrowed(DEFAULT_VIEW)).toBe(false);
    expect(ids(shownMaterials(CLASS, DEFAULT_VIEW, ["d2"], ["d4"]))).toEqual(["d1", "d2", "d3", "d4"]);
  });

  it("keeps only the scope's suggested materials, or only the selected ones", () => {
    expect(ids(shownMaterials(CLASS, view({ scope: "suggested" }), ["d2"], ["d1", "d4"]))).toEqual(["d1", "d4"]);
    expect(ids(shownMaterials(CLASS, view({ scope: "selected" }), ["d2", "d3"], ["d1"]))).toEqual(["d2", "d3"]);
  });

  it("searches inside what it was narrowed to, then sorts what is left", () => {
    const shown = shownMaterials(CLASS, view({ scope: "suggested", query: "cs330", sort: "recent" }), [], ["d1", "d2", "d3"]);
    expect(ids(shown)).toEqual(["d2", "d1"]);
  });

  it("counts a query or a narrower scope as narrowed, and blank space as neither", () => {
    expect(isNarrowed(view({ query: "lec" }))).toBe(true);
    expect(isNarrowed(view({ scope: "selected" }))).toBe(true);
    expect(isNarrowed(view({ query: "  " }))).toBe(false);
    expect(isNarrowed(view({ sort: "name" }))).toBe(false);
  });
});

describe("a quick pick over part of the list", () => {
  it("adds the shown rows to the selection, in the class's own order", () => {
    expect(selectAlso(["d3"], ["d4", "d1"], CLASS)).toEqual(["d1", "d3", "d4"]);
  });

  it("adds nothing twice, and leaves the selection as it was when it would", () => {
    const selected = ["d1", "d3"];
    expect(selectAlso(selected, ["d1"], CLASS)).toBe(selected);
  });

  it("fills the room the cap leaves rather than dropping what is already picked", () => {
    const many = Array.from({ length: 40 }, (_, i) => doc(`m${i}`, `Lecture ${i}.pdf`, "slides", `2026-09-${i + 1}`));
    const selected = many.slice(0, MAX_MATERIALS - 2).map(material => material.id);
    const next = selectAlso(selected, many.slice(-5).map(material => material.id), many);
    expect(next).toHaveLength(MAX_MATERIALS);
    expect(next.slice(0, MAX_MATERIALS - 2)).toEqual(selected);
  });

  it("adds nothing at all once the cap is reached", () => {
    const selected = Array.from({ length: MAX_MATERIALS }, (_, i) => `m${i}`);
    expect(selectAlso(selected, ["d1"], CLASS)).toBe(selected);
  });

  it("clears the shown rows and keeps the rest", () => {
    expect(deselect(["d1", "d2", "d3"], ["d2", "d4"])).toEqual(["d1", "d3"]);
  });
});
