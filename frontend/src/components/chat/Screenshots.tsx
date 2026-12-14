"use client";
// Screenshots a student attaches to a tutor message.
//
// Three ways in, because a screenshot arrives three ways: paste it (Ctrl/Cmd+V
// in the composer, how a screenshot usually arrives), drop it on the composer,
// or pick it with the camera button beside "+". Each one uploads straight away
// (POST /api/learn/loop/screenshot) and sits above the field as a thumbnail
// with its own Remove, so a student knows the picture got there before they
// send the message; the message then carries ids only (`image_ids`).
//
// The upload is eager on purpose. It is where the server writes the image's
// text record, which is what later turns of the session read in place of the
// picture (backend/services/tutor_screenshots.py), and doing it while the
// student is still typing keeps that cost off the turn they are waiting on.
//
// Under a sent message the same pictures show again, read back from
// GET /api/learn/loop/screenshot/{id} — never a bucket URL, so a screenshot is
// only ever served to the student it belongs to.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { cn } from "@/lib/cn";
import { ATTACHED_SCREENSHOTS_MAX } from "@/lib/inputLimits";
import { uploadScreenshot } from "@/lib/api/loop";
import { Icon } from "../Icon";

/** The media types the server stores, and the only ones the picker offers. */
export const SCREENSHOT_TYPES = ["image/png", "image/jpeg", "image/webp", "image/gif"] as const;
/** The server's own ceiling (`tutor_screenshots.MAX_UPLOAD_BYTES`): refused here first. */
export const SCREENSHOT_MAX_BYTES = 5 * 1024 * 1024;

/** A screenshot in the composer: uploading, then the server's row, or failed. */
export type PendingShot = {
  /** The local key while it uploads; the server's id once it has one. */
  key: string;
  /** An object URL of the file the student gave us — shown immediately. */
  preview: string;
  id?: string;
  error?: string;
};

/** A screenshot a sent message carried (the transcript's shape). */
export type SentShot = { id: string; width?: number | null; height?: number | null };

const isScreenshot = (file: File) => (SCREENSHOT_TYPES as readonly string[]).includes(file.type);

/** The image files in a paste or a drop, in order; [] when there are none. */
export function imageFilesOf(data: DataTransfer | null): File[] {
  return [...(data?.files ?? [])].filter(isScreenshot);
}

let nextKey = 0;

/** The screenshots picked in one composer, until its message is sent. */
export function useScreenshots(userId: string) {
  const [shots, setShots] = useState<PendingShot[]>([]);
  // The newest list, for the async upload's own update and for cleanup on
  // unmount — neither can read `shots` without going stale.
  const latest = useRef<PendingShot[]>([]);
  latest.current = shots;

  useEffect(() => () => { latest.current.forEach((s) => URL.revokeObjectURL(s.preview)); }, []);

  const add = useCallback((files: readonly File[]) => {
    if (!files.length || !userId) return;
    const room = ATTACHED_SCREENSHOTS_MAX - latest.current.length;
    files.slice(0, Math.max(0, room)).forEach((file) => {
      const key = `shot-${nextKey++}`;
      const preview = URL.createObjectURL(file);
      setShots((cur) => [...cur, { key, preview }]);
      if (file.size > SCREENSHOT_MAX_BYTES) {
        setShots((cur) => cur.map((s) => (s.key === key ? { ...s, error: "Too large (max 5 MB)" } : s)));
        return;
      }
      uploadScreenshot(userId, file)
        .then((r) => setShots((cur) => cur.map((s) => (s.key === key ? { ...s, id: r.id } : s))))
        .catch(() => setShots((cur) => cur.map((s) => (s.key === key ? { ...s, error: "Couldn't attach" } : s))));
    });
  }, [userId]);

  const remove = useCallback((key: string) => setShots((cur) => {
    cur.filter((s) => s.key === key).forEach((s) => URL.revokeObjectURL(s.preview));
    return cur.filter((s) => s.key !== key);
  }), []);

  const clear = useCallback(() => setShots((cur) => {
    cur.forEach((s) => URL.revokeObjectURL(s.preview));
    return [];
  }), []);

  return {
    shots,
    add,
    remove,
    clear,
    /** The ids to send with the message: only the ones that uploaded. */
    ids: shots.map((s) => s.id).filter((id): id is string => !!id),
    /** True while any thumbnail is still uploading — Send waits for it. */
    uploading: shots.some((s) => !s.id && !s.error),
    full: shots.length >= ATTACHED_SCREENSHOTS_MAX,
  };
}

const THUMB = "relative size-14 shrink-0 overflow-hidden rounded-sm border border-border bg-bg-subtle";
const REMOVE = cn(
  "absolute top-0.5 right-0.5 grid size-5 cursor-pointer place-items-center rounded-full border-0",
  "bg-bg/80 p-0 text-text-muted transition-colors duration-(--dur-fast) hover:text-text",
);

/** The screenshots picked for this message, above the field inside the card. */
export function ScreenshotThumbs({ shots, onRemove }: {
  shots: readonly PendingShot[];
  onRemove: (key: string) => void;
}) {
  if (shots.length === 0) return null;
  return (
    <ul className="m-0 flex list-none flex-wrap gap-1.5 px-3 pt-3 pb-0" aria-label="Attached screenshots"
      data-testid="tutor-screenshots">
      {shots.map((s, i) => (
        <li key={s.key} data-testid={`tutor-screenshot-${s.id ?? s.key}`} data-state={s.error ? "error" : s.id ? "ready" : "uploading"}
          className={THUMB}>
          {/* The student's own file, straight from the object URL: no round
              trip, so the thumbnail is there the instant they paste. */}
          <img src={s.preview} alt={`Screenshot ${i + 1}`} className={cn("size-full object-cover", !s.id && "opacity-60")} />
          {!s.id && !s.error && (
            <span className="absolute inset-0 grid place-items-center text-2xs text-text-dim">Attaching…</span>
          )}
          {s.error && (
            <span role="alert" className="absolute inset-0 grid place-items-center bg-bg/85 px-1 text-center text-2xs text-err">
              {s.error}
            </span>
          )}
          <button type="button" aria-label={`Remove screenshot ${i + 1}`} title="Remove"
            onClick={() => onRemove(s.key)} className={REMOVE}>
            <Icon name="x" size={11} />
          </button>
        </li>
      ))}
    </ul>
  );
}

/** The camera button beside "+": the third way in, for anyone who would rather
 *  pick a file than paste or drop one. */
export function ScreenshotButton({ onPick, disabled, className }: {
  onPick: (files: readonly File[]) => void;
  disabled?: boolean;
  className?: string;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <button type="button" data-testid="tutor-screenshot-button" aria-label="Attach a screenshot"
        title="Attach a screenshot" disabled={disabled} onClick={() => input.current?.click()}
        className={cn(className, disabled && "cursor-not-allowed opacity-50")}>
        <Icon name="image" size={16} />
      </button>
      <input ref={input} type="file" accept={SCREENSHOT_TYPES.join(",")} multiple hidden
        data-testid="tutor-screenshot-input"
        onChange={(e) => {
          onPick([...(e.target.files ?? [])].filter(isScreenshot));
          e.target.value = "";  // the same file twice in a row still fires onChange
        }} />
    </>
  );
}

/** The screenshots a sent message carried, under the student's bubble (none
 *  while the bubble itself is not painted, ChatMsg.visuallyHidden). */
export function SentScreenshots({ userId, shots, hidden }: {
  userId: string;
  shots?: readonly SentShot[];
  hidden?: boolean;
}) {
  if (!shots?.length || hidden) return null;
  return (
    <ul className="-mt-2.5 m-0 flex max-w-[70%] list-none flex-wrap justify-end gap-1.5 self-end p-0"
      aria-label="Attached screenshots" data-testid="tutor-sent-screenshots">
      {shots.map((s, i) => (
        <li key={s.id} data-testid={`tutor-sent-screenshot-${s.id}`} className={THUMB}>
          <img src={`/api/learn/loop/screenshot/${encodeURIComponent(s.id)}?user_id=${encodeURIComponent(userId)}`}
            alt={`Screenshot ${i + 1}`} className="size-full object-cover" loading="lazy" />
        </li>
      ))}
    </ul>
  );
}
