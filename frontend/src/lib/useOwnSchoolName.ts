"use client";
/**
 * The school a student typed themselves (`school_name` on their own
 * GET /api/profile/{id}), and whether a course surface offers Boston
 * University's catalog: the Courses & Semesters modal and the upload modal's
 * inline add (showCatalog).
 *
 * `undefined` while unknown (not asked yet, in flight, or the read failed):
 * callers then behave as for a BU student, as they did before. `null` = no
 * typed school. One read per student per page load, shared by every caller;
 * Settings' School field records a saved school through
 * `rememberOwnSchoolName`, which also outranks any read started before it.
 */
import React from "react";
import { fetchPublicProfile } from "@/lib/api";

interface OwnSchool {
  /** The school the student typed (school_name). */
  typed: string | null;
  /** The school the profile shows (from a school-bearing course, else the typed one). */
  shown: string | null;
}
const known = new Map<string, OwnSchool>();
const inFlight = new Map<string, Promise<void>>();
/** Bumped by every confirmed save: a read started under an older generation is dropped. */
const generation = new Map<string, number>();
const listeners = new Set<() => void>();

const clean = (v: string | null | undefined) => v?.trim() || null;

function load(userId: string): Promise<void> {
  let p = inFlight.get(userId);
  if (!p) {
    const gen = generation.get(userId) ?? 0;
    // Started in a .then, so a throw of any kind lands as a rejection.
    p = Promise.resolve().then(() => fetchPublicProfile(userId)).then(
      prof => {
        if ((generation.get(userId) ?? 0) === gen) {
          known.set(userId, { typed: clean(prof.school_name), shown: clean(prof.school) });
        }
      },
      err => {
        inFlight.delete(userId);
        throw err;
      },
    );
    inFlight.set(userId, p);
  }
  return p;
}

/** Records a school the student just saved, so open surfaces follow it. */
export function rememberOwnSchoolName(userId: string, value: string | null): void {
  generation.set(userId, (generation.get(userId) ?? 0) + 1);
  const prev = known.get(userId);
  const typed = clean(value);
  // A school shown from courses stays; one that was only the typed name follows it.
  const shown = prev?.shown && prev.shown !== prev.typed ? prev.shown : typed;
  known.set(userId, { typed, shown });
  inFlight.delete(userId);
  listeners.forEach(l => l());
}

/** Test hook: forget every student's answer. */
export function resetOwnSchoolNameCache(): void {
  known.clear();
  inFlight.clear();
  generation.clear();
}

/**
 * Whether to offer the catalog: always, unless the student typed a school
 * AND holds no catalog course (a BU student who typed "Boston University"
 * keeps it). Unknown = the catalog.
 */
export function showCatalog(
  schoolName: string | null | undefined,
  courses: ReadonlyArray<{ custom?: boolean }>,
): boolean {
  if (!schoolName) return true;
  return courses.some(c => !c.custom);
}

/** The student's own school answer, read once (undefined while unknown). */
function useOwnSchool(userId: string | null | undefined, enabled: boolean): OwnSchool | undefined {
  const [, bump] = React.useReducer((n: number) => n + 1, 0);
  React.useEffect(() => {
    listeners.add(bump);
    return () => { listeners.delete(bump); };
  }, []);
  React.useEffect(() => {
    if (!userId || !enabled || known.has(userId)) return;
    let live = true;
    load(userId).then(() => { if (live) bump(); }, () => {});
    return () => { live = false; };
  }, [userId, enabled]);
  return userId ? known.get(userId) : undefined;
}

/** The typed school, `null` for none, `undefined` while unknown. Asks only while `enabled`. */
export function useOwnSchoolName(userId: string | null | undefined, enabled = true): string | null | undefined {
  const own = useOwnSchool(userId, enabled);
  return own === undefined ? undefined : own.typed;
}

/**
 * Whether the student's school is one Sapling doesn't list: they typed it and
 * no course gives them a listed one. Such a student has no classmates on
 * Sapling yet (directory, school-scoped lists). `undefined` while unknown.
 */
export function isUnlistedSchool(own: OwnSchool): boolean {
  return own.typed !== null && (own.shown === null || own.shown === own.typed);
}

export function useUnlistedSchool(userId: string | null | undefined, enabled = true): boolean | undefined {
  const own = useOwnSchool(userId, enabled);
  return own === undefined ? undefined : isUnlistedSchool(own);
}
