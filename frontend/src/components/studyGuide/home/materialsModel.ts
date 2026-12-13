/**
 * Finding one material among a class's many: the Materials checklist's
 * search, its orderings and what it narrows to.
 *
 * Pure, and about what is *shown* only. The selection itself stays in the
 * class's own order (`inListOrder`), so sorting or searching never changes
 * the request a guide is written from.
 */
import { sentenceCase } from "@/lib/sentenceCase";
import type { MaterialOption } from "@/lib/studyGuide/types";

import { MAX_MATERIALS, inListOrder } from "./newGuideModel";

/** From this many materials up, the checklist offers search and sort. Below
 *  it the whole list is on screen and a toolbar is only noise. */
export const FILTERS_FROM = 6;

export type MaterialSort = "oldest" | "recent" | "name" | "name_desc" | "type";

/** A class lists its materials oldest first (lectures in the order they were
 *  given), so "Oldest first" is the order the checklist opens in. */
export const DEFAULT_SORT: MaterialSort = "oldest";

export const MATERIAL_SORTS: { key: MaterialSort; label: string }[] = [
  { key: "oldest", label: "Oldest first" },
  { key: "recent", label: "Most recent" },
  { key: "name", label: "Name A–Z" },
  { key: "name_desc", label: "Name Z–A" },
  { key: "type", label: "Type" },
];

/** Which materials the list keeps: every one, the scope's suggested ones, or
 *  the ones already selected. */
export type MaterialScope = "all" | "suggested" | "selected";

export const MATERIAL_SCOPES: { key: MaterialScope; label: string }[] = [
  { key: "all", label: "All" },
  { key: "suggested", label: "Suggested" },
  { key: "selected", label: "Selected" },
];

/** "Lecture notes", "Slides": a material's category as words. */
export const categoryText = (category: string): string => sentenceCase(category.replace(/_/g, " "));

/**
 * Searchable text: lower case, and every run of anything but a letter or a
 * digit a single space. "CS330-F26-Lec19-seqalign.pdf" then answers to
 * "lec19", to "seqalign" and to "cs330 lec19" alike.
 */
const normalize = (text: string): string => text.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

const haystack = (material: MaterialOption): string =>
  `${normalize(material.file_name)} ${normalize(categoryText(material.category))}`;

/** A query is its words, each of which the material must have somewhere. */
const terms = (query: string): string[] => normalize(query).split(" ").filter(Boolean);

/** The materials every word of the query is in (file name or type). */
export function searchMaterials(materials: MaterialOption[], query: string): MaterialOption[] {
  const words = terms(query);
  if (!words.length) return materials;
  return materials.filter(material => {
    const text = haystack(material);
    return words.every(word => text.includes(word));
  });
}

/** "Lecture 2" before "Lecture 10": numbers in a name count as numbers. */
const byName = (a: MaterialOption, b: MaterialOption): number =>
  a.file_name.localeCompare(b.file_name, undefined, { numeric: true, sensitivity: "base" });

/**
 * A sorted copy.
 *
 * A class hands its materials over oldest first (`alist_materials` orders on
 * created_at, then id), so chronological order is that list and its reverse
 * — never a re-sort on the dates, which a bulk upload gives all alike and
 * which would then shuffle on every render. The other orderings settle a tie
 * on the class's order for the same reason.
 */
export function sortMaterials(materials: MaterialOption[], sort: MaterialSort): MaterialOption[] {
  if (sort === "oldest") return materials;
  if (sort === "recent") return [...materials].reverse();
  const at = new Map(materials.map((material, i) => [material.id, i]));
  const given = (a: MaterialOption, b: MaterialOption) => (at.get(a.id) ?? 0) - (at.get(b.id) ?? 0);
  const order: Record<"name" | "name_desc" | "type", (a: MaterialOption, b: MaterialOption) => number> = {
    name: (a, b) => byName(a, b) || given(a, b),
    name_desc: (a, b) => -byName(a, b) || given(a, b),
    type: (a, b) => categoryText(a.category).localeCompare(categoryText(b.category)) || byName(a, b) || given(a, b),
  };
  return [...materials].sort(order[sort]);
}

export interface MaterialView {
  query: string;
  sort: MaterialSort;
  scope: MaterialScope;
}

export const DEFAULT_VIEW: MaterialView = { query: "", sort: DEFAULT_SORT, scope: "all" };

/** The view shows less than the whole list (so the quick picks act on what is
 *  shown, and the count says how many that is). */
export const isNarrowed = (view: MaterialView): boolean => view.scope !== "all" || terms(view.query).length > 0;

/** The materials the checklist shows, in the order it shows them. */
export function shownMaterials(
  materials: MaterialOption[],
  view: MaterialView,
  selected: string[],
  suggested: string[],
): MaterialOption[] {
  const keep = new Set(view.scope === "suggested" ? suggested : selected);
  const narrowed = view.scope === "all" ? materials : materials.filter(material => keep.has(material.id));
  return sortMaterials(searchMaterials(narrowed, view.query), view.sort);
}

/**
 * The selection with `ids` added, in the class's own order. Only as many as
 * the cap has room for: a quick pick over part of the list adds to what is
 * already selected rather than quietly dropping some of it.
 */
export function selectAlso(selected: string[], ids: string[], materials: MaterialOption[]): string[] {
  const room = MAX_MATERIALS - selected.length;
  if (room <= 0) return selected;
  const already = new Set(selected);
  const added = ids.filter(id => !already.has(id)).slice(0, room);
  return added.length ? inListOrder([...selected, ...added], materials) : selected;
}

/** The selection without `ids`. */
export function deselect(selected: string[], ids: string[]): string[] {
  const drop = new Set(ids);
  return selected.filter(id => !drop.has(id));
}
