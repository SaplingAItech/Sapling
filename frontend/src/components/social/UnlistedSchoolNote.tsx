"use client";

/**
 * What a student at a school Sapling doesn't list sees where classmates would
 * be (the directory, an empty friends list): who shows up here and when, and
 * what still works today: study rooms and invite links.
 */
import React from "react";
import { EmptyState } from "@/components/ui";

export const UNLISTED_SCHOOL_TITLE = "Your classmates will show up here";
export const UNLISTED_SCHOOL_BODY =
  "Students show up here once your school is on Sapling. Until then, study rooms and invite links still work: create a room and share its code with your classmates.";

export function UnlistedSchoolNote({ testid, compact = false }: { testid: string; compact?: boolean }) {
  if (compact) {
    return (
      <p className="m-0 text-sm text-text-muted" data-testid={testid}>
        {UNLISTED_SCHOOL_BODY}
      </p>
    );
  }
  return <EmptyState testid={testid} icon="users" title={UNLISTED_SCHOOL_TITLE} body={UNLISTED_SCHOOL_BODY} />;
}
