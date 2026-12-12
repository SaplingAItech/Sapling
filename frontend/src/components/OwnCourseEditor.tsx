"use client";

/**
 * The inline editor for one of the student's own (typed) courses, opened by
 * its row's Edit in the Courses & Semesters hub: code, name, credits and a
 * description (what the tutor reads about it),
 * saved through PATCH /api/graph/{uid}/courses/{id}/custom. Only what changed
 * is sent. A code and name another of the student's own courses has already
 * (409 `course_exists`) is said in the form's live line, which keeps the
 * fields as typed.
 */
import React from "react";
import { updateCustomCourse, type CustomCoursePatch, type EnrolledCourse } from "@/lib/api";
import { errorCodeOf, humanizeError, statusOf } from "@/lib/errorMessage";
import { useToast } from "./ToastProvider";
import { CustomCourseForm } from "./CustomCourseForm";

export const COURSE_EXISTS_MESSAGE = "You already have a course with that code and name.";

/** The fields that differ from the course as it is. */
export function customCoursePatch(
  course: Pick<EnrolledCourse, "course_code" | "course_name" | "credits" | "description">,
  code: string, name: string, credits: number | null, description: string | null,
): CustomCoursePatch {
  const patch: CustomCoursePatch = {};
  if (code !== (course.course_code ?? "")) patch.course_code = code;
  if (name !== course.course_name) patch.course_name = name;
  if (credits !== (course.credits ?? null)) patch.credits = credits;
  if (description !== (course.description?.trim() || null)) patch.description = description;
  return patch;
}

export function OwnCourseEditor({ userId, course, onDone, onChanged }: {
  userId: string;
  course: EnrolledCourse;
  /** Closes the editor (saved or cancelled). */
  onDone: () => void;
  onChanged: () => Promise<void> | void;
}) {
  const toast = useToast();
  const [message, setMessage] = React.useState("");
  const save = async (code: string, name: string, credits: number | null, description: string | null): Promise<boolean> => {
    const patch = customCoursePatch(course, code, name, credits, description);
    if (Object.keys(patch).length === 0) {
      onDone();
      return true;
    }
    setMessage("");
    try {
      await updateCustomCourse(userId, course.course_id, patch);
      toast.success(`Saved ${code || name}`);
      await onChanged();
      onDone();
      return true;
    } catch (err) {
      setMessage(statusOf(err) === 409 && errorCodeOf(err) === "course_exists"
        ? COURSE_EXISTS_MESSAGE
        : humanizeError(err, "Couldn't save that course. Try again."));
      return false;
    }
  };
  return (
    <div
      role="group"
      aria-label={`Edit ${course.course_code || course.course_name}`}
      className="px-2.5 pt-2 pb-1"
      data-testid={`manage-courses-editor-${course.course_id}`}
    >
      <CustomCourseForm
        testidPrefix="manage-courses-edit"
        withCredits
        withDescription
        initial={{
          code: course.course_code ?? "", name: course.course_name, credits: course.credits ?? null,
          description: course.description ?? "",
        }}
        clearOnAdd={false}
        autoFocus
        addLabel="Save"
        busyLabel="Saving…"
        message={message}
        onAdd={save}
        onCancel={onDone}
      />
    </div>
  );
}
