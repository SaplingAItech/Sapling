"use client";
import React from "react";

import { SearchField } from "@/components/ui/SearchField";
import { SearchFieldDivider, SearchFieldMenu } from "@/components/ui/SearchFieldMenu";
import { cn } from "@/lib/cn";
import type { MaterialOption } from "@/lib/studyGuide/types";

import { FIELD_NOTE, Field, TEXT_ACTION } from "./Field";
import { GuideGlyph } from "./GuideGlyphs";
import {
  DEFAULT_VIEW,
  FILTERS_FROM,
  MATERIAL_SCOPES,
  MATERIAL_SORTS,
  categoryText,
  isNarrowed,
  shownMaterials,
  type MaterialView,
} from "./materialsModel";
import { MAX_MATERIALS, atCap } from "./newGuideModel";

export interface MaterialTilesProps {
  materials: MaterialOption[];
  /** The selected material ids. */
  selected: string[];
  /** The chosen scope's suggested material ids (a "Suggested" tag). */
  suggested: string[];
  onToggle: (id: string) => void;
  onSuggested: () => void;
  /** Selects `ids`, or every material when they are left out. */
  onAll: (ids?: string[]) => void;
  /** Deselects `ids`, or every material when they are left out. */
  onNone: (ids?: string[]) => void;
  onUpload: () => void;
}

/**
 * The class's materials as a checklist (each row a checkbox), the quick picks
 * and the count above it, and a last row that adds one. Past the cap a row
 * can be turned off but not on.
 *
 * A term of lectures is a long list to find one file in, so from
 * `FILTERS_FROM` materials up the checklist carries the house search field,
 * with its sort and what to show inside it (`ui/SearchFieldMenu`, the Library
 * header's pattern). Those change what is *shown* only: the selection keeps
 * the class's own order, and a quick pick over a narrowed list adds to or
 * clears just the rows on screen.
 */
export function MaterialTiles({ materials, selected, suggested, onToggle, onSuggested, onAll, onNone, onUpload }: MaterialTilesProps) {
  const [view, setView] = React.useState<MaterialView>(DEFAULT_VIEW);
  const full = atCap(selected);
  const tagged = new Set(suggested);
  const filters = materials.length >= FILTERS_FROM;
  // Without the toolbar there is nothing to narrow with, so a view left over
  // from a longer list never hides anything.
  const live = filters ? view : DEFAULT_VIEW;
  const narrowed = isNarrowed(live);
  const shown = shownMaterials(materials, live, selected, suggested);
  // Unnarrowed, the quick picks stay the whole list's, as they have always
  // been: All replaces the selection, None empties it.
  const picks = narrowed ? shown.map(material => material.id) : undefined;

  const aside = (
    <span className="flex flex-wrap items-center gap-x-1">
      <span className={FIELD_NOTE} data-testid="guide-new-materials-count">
        {materials.length
          ? `${selected.length} of ${materials.length} selected${narrowed ? ` · ${shown.length} shown` : ""}`
          : "This class has none yet. Add one to make a guide."}
      </span>
      {materials.length > 0 && (
        <>
          <button type="button" className={TEXT_ACTION} data-testid="guide-new-materials-suggested" onClick={onSuggested}>Suggested</button>
          <button type="button" className={TEXT_ACTION} data-testid="guide-new-materials-all" onClick={() => onAll(picks)}>
            {narrowed ? "All shown" : "All"}
          </button>
          <button type="button" className={TEXT_ACTION} data-testid="guide-new-materials-none" onClick={() => onNone(picks)}>
            {narrowed ? "None shown" : "None"}
          </button>
        </>
      )}
    </span>
  );

  return (
    <Field label="Materials" aside={aside}>
      {filters && (
        <MaterialToolbar
          view={view}
          onView={setView}
          shown={shown.length}
          counts={{ all: materials.length, suggested: suggested.length, selected: selected.length }}
        />
      )}
      {shown.length > 0 && (
        <ul className="m-0 flex max-h-72 list-none flex-col gap-1 overflow-y-auto overscroll-contain p-0">
          {shown.map(material => {
            const on = selected.includes(material.id);
            const blocked = full && !on;
            return (
              <li key={material.id}>
                <button
                  type="button"
                  role="checkbox"
                  aria-checked={on}
                  aria-disabled={blocked || undefined}
                  data-testid={`guide-new-material-${material.id}`}
                  onClick={() => onToggle(material.id)}
                  className={cn(
                    "box-border flex min-h-9.5 w-full cursor-pointer items-center gap-2.5 rounded-md border-0 bg-ink-50 px-2.5 py-1 text-left font-sans text-md text-text hover:bg-ink-100",
                    blocked && "cursor-not-allowed text-ink-400 hover:bg-ink-50",
                  )}
                >
                  <span
                    aria-hidden="true"
                    className={cn(
                      "box-border flex size-4.5 shrink-0 items-center justify-center rounded-xs border border-border-strong bg-bg-panel text-transparent",
                      on && "border-accent bg-accent text-text-on-fill",
                    )}
                  >
                    <GuideGlyph name="check" size={12} strokeWidth={3} />
                  </span>
                  <span className="min-w-0 flex-1 truncate">{material.file_name}</span>
                  {tagged.has(material.id) && (
                    <span className="inline-flex h-4.5 shrink-0 items-center rounded-full bg-sap-100 px-1.75 text-xs font-semibold text-sap-700">Suggested</span>
                  )}
                  <span className={cn("w-20 shrink-0 truncate text-right text-sm", blocked ? "text-ink-400" : "text-ink-500")}>
                    {categoryText(material.category)}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {materials.length > 0 && shown.length === 0 && (
        <p className={cn(FIELD_NOTE, "m-0")} role="status" data-testid="guide-new-materials-empty">
          {emptyNote(live)}{" "}
          <button type="button" className={TEXT_ACTION} data-testid="guide-new-materials-reset" onClick={() => setView(DEFAULT_VIEW)}>
            Show all materials
          </button>
        </p>
      )}
      <button
        type="button"
        data-testid="guide-new-upload"
        onClick={onUpload}
        className="flex h-10 w-full cursor-pointer items-center gap-2 rounded-md border border-dashed border-border-strong bg-transparent px-3 font-sans text-md font-semibold text-brand-forest hover:bg-sap-50"
      >
        <GuideGlyph name="plus" size={14} strokeWidth={2} /> Add from Library or upload
      </button>
      {full && (
        <p className={cn(FIELD_NOTE, "m-0")} role="status" data-testid="guide-new-materials-cap">
          A guide uses up to {MAX_MATERIALS} materials. Turn one off to add another.
        </p>
      )}
    </Field>
  );
}

/** Why the checklist came up empty: the search, or what it was asked to show. */
function emptyNote(view: MaterialView): string {
  const query = view.query.trim();
  if (query) return `No materials match “${query}”.`;
  if (view.scope === "suggested") return "This one suggests no materials.";
  return "Nothing is selected yet.";
}

/** The checklist's search, with its sort and what to show inside it. */
function MaterialToolbar({ view, onView, shown, counts }: {
  view: MaterialView;
  onView: (view: MaterialView) => void;
  /** How many rows the view leaves, for the field's live region. */
  shown: number;
  counts: { all: number; suggested: number; selected: number };
}) {
  return (
    <SearchField
      size="sm"
      testid="guide-new-materials-search"
      label="Search this class's materials"
      placeholder="Search materials"
      value={view.query}
      onChange={query => onView({ ...view, query })}
      status={view.query.trim() ? `${shown} of ${counts.all} materials shown` : ""}
      trailing={
        <>
          <SearchFieldMenu
            label="Show"
            size="sm"
            testid="guide-new-materials-scope"
            value={view.scope}
            options={MATERIAL_SCOPES.map(option => ({ value: option.key, label: option.label, count: counts[option.key] }))}
            onChange={scope => onView({ ...view, scope })}
          />
          <SearchFieldDivider />
          <SearchFieldMenu
            label="Sort"
            size="sm"
            testid="guide-new-materials-sort"
            value={view.sort}
            options={MATERIAL_SORTS.map(option => ({ value: option.key, label: option.label }))}
            onChange={sort => onView({ ...view, sort })}
          />
        </>
      }
    />
  );
}
