"use client";
import React from "react";
import { cn } from "@/lib/cn";

/** Tile size, and the icon at about 58% of it. */
const SIZE = {
  sm: { box: "w-8 h-8 rounded-xs", icon: 19 },
  md: { box: "w-9 h-9 rounded-sm", icon: 21 },
  lg: { box: "w-12 h-12 rounded-sm", icon: 28 },
  xl: { box: "w-13 h-13 rounded-sm", icon: 30 },
} as const;

/**
 * The mark Sapling shows for the Claude connection (Settings, the consent
 * page, the Notes review bar): a generic AI assistant icon, drawn for Sapling.
 * Never Anthropic's logo or starburst: its trademark guidelines need
 * permission first (owner decision, Dec 2026). Drawn only here, so an
 * approved asset can replace it in one place.
 */
export function ClaudeMark({ size = "md", className }: { size?: keyof typeof SIZE; className?: string }) {
  const s = SIZE[size];
  return (
    <span
      aria-hidden
      data-claude-mark=""
      className={cn(s.box, "shrink-0 bg-accent-soft border border-accent-border flex items-center justify-center text-brand-forest", className)}
    >
      <svg
        width={s.icon}
        height={s.icon}
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.7}
        strokeLinecap="round"
        strokeLinejoin="round"
        focusable="false"
      >
        <rect x="4" y="8" width="16" height="12" rx="4" />
        <path d="M12 8V5" />
        <circle cx="12" cy="3.6" r="1.4" />
        <path d="M2 13v3M22 13v3" />
        <circle cx="9.2" cy="13.6" r="1.3" fill="currentColor" stroke="none" />
        <circle cx="14.8" cy="13.6" r="1.3" fill="currentColor" stroke="none" />
        <path d="M10 17.2h4" />
      </svg>
    </span>
  );
}
