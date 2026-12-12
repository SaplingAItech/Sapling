/**
 * Settings → Preferences → Profile visibility: the choices a student is
 * offered and what each means. "Only people at your school" (`school`) needs a
 * school Sapling lists: a student whose school it doesn't list
 * (lib/useOwnSchoolName.ts useUnlistedSchool) isn't offered it, and the
 * backend refuses it for them (422 `no_listed_school`).
 */
export const VISIBILITIES = ["public", "school", "private"] as const;

const VISIBILITY_HELP: Record<string, string> = {
  public: "Anyone on Sapling can find you and open your profile.",
  school: "Only people at your school can find you and open your profile.",
  private: "You are left out of the directory and of matching.",
};

export const NO_LISTED_SCHOOL_NOTE =
  "“School” isn't offered: Sapling doesn't list your school yet.";
export const NO_LISTED_SCHOOL_ERROR =
  "Only people at your school can't be chosen: Sapling doesn't list your school yet.";

/** The choices on offer. A setting already on `school` keeps its choice on show. */
export function visibilityOptions(unlisted: boolean | undefined, current: string | null | undefined): string[] {
  return VISIBILITIES.filter(v => v !== "school" || !unlisted || current === "school");
}

/** The line under the row: what the picked choice means, and why `school` is missing. */
export function visibilityHelp(value: string | null | undefined, unlisted?: boolean): string {
  const help = VISIBILITY_HELP[value ?? "public"] ?? VISIBILITY_HELP.public;
  return unlisted ? `${help} ${NO_LISTED_SCHOOL_NOTE}` : help;
}
