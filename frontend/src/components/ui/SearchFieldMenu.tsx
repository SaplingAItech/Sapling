"use client";
import React from "react";
import { Icon } from "@/components/Icon";
import { cn } from "@/lib/cn";
import { Menu, MenuContent, MenuRadioGroup, MenuRadioItem, MenuTrigger } from "./Menu";

/**
 * SearchFieldMenu — a sort or filter choice that lives INSIDE a SearchField,
 * passed as its `trailing`: "Sort  Most recent ⌄", the Library header's look.
 *
 * The rule it serves: a single-choice dropdown that sorts or narrows the
 * results a field searches belongs in the field, so the query and the ways
 * to order or narrow it read as one control. Chip rows (every option and its
 * state visible at once), on/off toggles, view switches and actions stay
 * outside the field.
 *
 * The trigger shows its `label` muted and the current choice in bold; the
 * menu is `ui/Menu` (Radix), so Arrow keys, Enter, Esc and focus return are
 * Radix's. Separate two of them with `SearchFieldDivider`.
 *
 * `size` sizes the panel as well as the trigger. `ui/Menu`'s own rows are
 * finger-sized (44px, 14px text, a 210px panel) because it is an ACTIONS
 * menu; at `sm` — a toolbar or table field, where the whole control is 36px
 * tall — that panel reads as a dialog dropped under a chip. So `sm` opens
 * the compact picker instead, on `CustomSelect`'s row metrics (`SELECT_OPTION`),
 * which is the house look for a single-choice list this size. `md`/`lg` keep
 * the finger-sized rows.
 *
 * An option may carry a colour `swatch` (a 9px square before its label, also
 * shown on the trigger while it is the choice; `"none"` draws an empty one,
 * for an "All" row in a coloured list) and a `count` (muted, after the label),
 * as the Library's Type menu does.
 */
export interface SearchFieldMenuOption<V extends string> {
  value: V;
  label: string;
  /** A CSS colour (data-driven, so an inline style), or "none" for an outline. */
  swatch?: string;
  count?: number;
}

export interface SearchFieldMenuProps<V extends string> {
  /** What the choice is, shown before it: "Sort", "Type", "Rarity". */
  label: string;
  value: V;
  options: SearchFieldMenuOption<V>[];
  onChange: (value: V) => void;
  /** Match the SearchField's `size`. Default `md`. */
  size?: "sm" | "md" | "lg";
  /** On the trigger; each option is `${testid}-${value}`. */
  testid?: string;
}

const TRIGGER = {
  sm: "h-7 px-2 gap-1 text-md",
  md: "h-8 px-2 gap-1.5 text-base",
  lg: "h-10 px-2.5 gap-2 text-base",
} as const;

/** The panel each size opens: the compact picker at `sm` (`SELECT_OPTION`'s
 *  own padding, gap and rounding: `py-[7px] px-2.5 rounded-sm gap-1.5`, and
 *  its 12px `sm` font), `ui/Menu`'s own (`width`/`item` left out, so its
 *  defaults stand) at `md` and `lg`. */
const PANEL = {
  sm: {
    width: "w-auto min-w-40 max-w-70 p-1",
    item: "min-h-0 gap-1.5 px-2.5 py-1.75 text-sm font-normal",
    check: 12,
  },
  md: { width: undefined, item: undefined, check: 14 },
  lg: { width: undefined, item: undefined, check: 14 },
} as const;

export function SearchFieldMenu<V extends string>({
  label,
  value,
  options,
  onChange,
  size = "md",
  testid,
}: SearchFieldMenuProps<V>) {
  const chosen = options.find((o) => o.value === value);
  const current = chosen?.label ?? value;
  const panel = PANEL[size];
  return (
    <Menu>
      <MenuTrigger asChild>
        <button
          type="button"
          data-testid={testid}
          aria-label={`${label}: ${current}`}
          className={cn(
            "group inline-flex items-center shrink-0 rounded-sm whitespace-nowrap text-text-muted cursor-pointer",
            "hover:bg-bg-subtle data-[state=open]:bg-bg-soft",
            TRIGGER[size],
          )}
        >
          {label}
          <span className="inline-flex items-center gap-1.5 font-semibold text-text">
            {chosen?.swatch && chosen.swatch !== "none" && <Swatch color={chosen.swatch} />}
            {current}
          </span>
          <span
            aria-hidden="true"
            className="grid transition-transform duration-[var(--dur-fast)] group-data-[state=open]:rotate-180 motion-reduce:transition-none"
          >
            <Icon name="chevron-down" size={10} />
          </span>
        </button>
      </MenuTrigger>
      <MenuContent label={label} align="end" width={panel.width} sideOffset={size === "sm" ? 4 : undefined}>
        <MenuRadioGroup value={value} onValueChange={(v) => onChange(v as V)}>
          {options.map((o) => (
            <MenuRadioItem
              key={o.value}
              value={o.value}
              data-testid={testid ? `${testid}-${o.value}` : undefined}
              className={panel.item}
              check={<Icon name="check" size={panel.check} />}
            >
              <span className={cn("flex flex-1 items-center min-w-0", size === "sm" ? "gap-2" : "gap-2.5")}>
                {o.swatch !== undefined && <Swatch color={o.swatch} />}
                <span className="flex-1">{o.label}</span>
                {o.count !== undefined && (
                  <span className={cn("font-normal text-text-muted tabular-nums", size === "sm" ? "text-sm" : "text-md")}>{o.count}</span>
                )}
              </span>
            </MenuRadioItem>
          ))}
        </MenuRadioGroup>
      </MenuContent>
    </Menu>
  );
}

function Swatch({ color }: { color: string }) {
  return color === "none" ? (
    <span aria-hidden="true" className="size-[9px] shrink-0 rounded-[2px] border-[1.5px] border-ink-400" />
  ) : (
    <span aria-hidden="true" className="size-[9px] shrink-0 rounded-[2px]" style={{ background: color }} />
  );
}

/** The hairline between two SearchFieldMenus (or before the first, after a
 *  long placeholder). */
export function SearchFieldDivider() {
  return <span aria-hidden="true" className="w-px h-5 shrink-0 mx-1 bg-border-strong" />;
}
