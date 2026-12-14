"use client";
import React from "react";
import { Button } from "@/components/ui/Button";
import { SeedSourcePicker } from "@/components/seed/SeedSourcePicker";
import { SeedProgress } from "@/components/seed/SeedProgress";
import { SeedResultPanel } from "@/components/seed/SeedResultPanel";
import { contentsSentence } from "@/components/seed/seedSummary";
import { useUser } from "@/context/UserContext";
import { getLocalSeedSources, getLocalSeedStatus, startLocalSeed, type LocalSeedStatus } from "@/lib/api";
import { extractErrorDetail, humanizeError, statusOf } from "@/lib/errorMessage";
import type { SeedSource } from "@/lib/types";

const POLL_MS = 2000;
const DEMO = "local_demo";

type Phase =
  | { kind: "choose" }
  | { kind: "confirm" }
  | { kind: "running"; status: LocalSeedStatus | null }
  | { kind: "done"; status: LocalSeedStatus }
  | { kind: "failed"; message: string; detail: string | null };

/**
 * Settings → Data → "Developer": reseed my own account (local stack only;
 * docs/design/seed-unification.md §4). Rendered only when GET
 * /api/auth/local-seed/sources answers, which it does on a developer's local
 * backend alone (404 everywhere else, and any failure hides the card too).
 *
 * Pick a source (SeedSourcePicker), confirm in words what it replaces (no
 * type-to-confirm: it is the developer's own local account), then POST
 * /api/auth/local-seed and follow GET every 2 s with SeedProgress, ending in
 * SeedResultPanel; a finished run re-reads the profile so the app shows the
 * new data.
 */
export function DeveloperReseedCard() {
  const { refreshProfile } = useUser();
  const [sources, setSources] = React.useState<SeedSource[] | null>(null);
  const [value, setValue] = React.useState(DEMO);
  const [phase, setPhase] = React.useState<Phase>({ kind: "choose" });
  const [starting, setStarting] = React.useState(false);
  const alive = React.useRef(true);
  const timer = React.useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const id = React.useId();

  const follow = React.useCallback(() => {
    clearTimeout(timer.current);
    const poll = async () => {
      try {
        const s = await getLocalSeedStatus();
        if (!alive.current) return;
        if (s.state === "ready") {
          setPhase({ kind: "done", status: s });
          void refreshProfile();
          return;
        }
        if (s.state === "failed") {
          setPhase({ kind: "failed", message: s.error || "The reseed did not finish.", detail: s.error_detail ?? null });
          return;
        }
        setPhase({ kind: "running", status: s });
      } catch (err) {
        if (!alive.current) return;
        if (statusOf(err) === 404 || statusOf(err) === 401) {
          setPhase({ kind: "failed", message: humanizeError(err, "The local backend stopped answering."), detail: null });
          return;
        }
        // A restarting dev backend: keep following.
      }
      timer.current = setTimeout(() => void poll(), POLL_MS);
    };
    void poll();
  }, [refreshProfile]);

  React.useEffect(() => {
    alive.current = true;
    const open = async () => {
      let found: SeedSource[];
      try {
        found = (await getLocalSeedSources()).sources;
      } catch {
        return; // not a local backend (404), or no answer: no card
      }
      if (!alive.current || found.length === 0) return;
      setSources(found);
      setValue(found.some((s) => s.key === DEMO) ? DEMO : found[0].key);
      // A run already going (another tab, the sign-in seed): follow it.
      const s = await getLocalSeedStatus().catch(() => null);
      if (alive.current && s?.state === "seeding") {
        setPhase({ kind: "running", status: s });
        follow();
      }
    };
    void open();
    return () => {
      alive.current = false;
      clearTimeout(timer.current);
    };
  }, [follow]);

  if (!sources) return null;
  const chosen = sources.find((s) => s.key === value) ?? null;

  const start = async () => {
    if (!chosen) return;
    setStarting(true);
    try {
      await startLocalSeed(chosen.key);
      if (!alive.current) return;
      setPhase({ kind: "running", status: { state: "seeding", source: chosen.key, started_at: new Date().toISOString() } });
      follow();
    } catch (err) {
      if (!alive.current) return;
      if (statusOf(err) === 409) {
        // A run is going already: follow it instead.
        setPhase({ kind: "running", status: null });
        follow();
        return;
      }
      setPhase({ kind: "failed", message: humanizeError(err, "Couldn't start the reseed."), detail: extractErrorDetail(err).detail ?? null });
    } finally {
      if (alive.current) setStarting(false);
    }
  };

  const reset = () => setPhase({ kind: "choose" });
  const label = chosen?.label ?? value;

  return (
    <section aria-labelledby={`${id}-h`} data-testid="settings-developer" className="mt-7 pt-6 border-t border-t-border grid gap-3">
      <div>
        <h3 id={`${id}-h`} className="text-md font-semibold m-0 mb-1">Developer</h3>
        <p className="text-sm text-text-dim m-0">
          Your local stack only. Replace your own study data with a sample dataset, to try a screen with
          something in it.
        </p>
      </div>
      <Body
        phase={phase}
        sources={sources}
        value={value}
        onValue={setValue}
        chosen={chosen}
        label={label}
        starting={starting}
        onReview={() => setPhase({ kind: "confirm" })}
        onStart={() => void start()}
        onReset={reset}
      />
    </section>
  );
}

function Body({ phase, sources, value, onValue, chosen, label, starting, onReview, onStart, onReset }: {
  phase: Phase;
  sources: SeedSource[];
  value: string;
  onValue: (k: string) => void;
  chosen: SeedSource | null;
  label: string;
  starting: boolean;
  onReview: () => void;
  onStart: () => void;
  onReset: () => void;
}) {
  if (phase.kind === "running") {
    return (
      <SeedProgress
        testid="settings-reseed-progress"
        title={`Reseeding with ${label}`}
        state="running"
        stage={phase.status?.stage ?? null}
        startedAt={phase.status?.started_at ?? null}
      />
    );
  }
  if (phase.kind === "done") {
    const r = phase.status.result;
    return (
      <SeedResultPanel
        tone="success"
        testid="settings-reseed-result"
        autoFocus
        heading="Your account is reseeded"
        sections={r ? [
          { label: "Added", counts: r.created, testid: "settings-reseed-added" },
          { label: "Replaced", counts: r.wiped, testid: "settings-reseed-replaced" },
        ] : []}
        actions={<Button data-testid="settings-reseed-done" onClick={onReset}>Done</Button>}
      />
    );
  }
  if (phase.kind === "failed") {
    return (
      <SeedResultPanel
        tone="error"
        testid="settings-reseed-error"
        autoFocus
        heading="The reseed didn't finish"
        message={phase.message}
        detail={phase.detail}
        actions={
          <>
            <Button data-testid="settings-reseed-done" onClick={onReset}>Done</Button>
            <Button variant="primary" data-testid="settings-reseed-retry" disabled={starting} onClick={onStart}>
              Try again
            </Button>
          </>
        }
      />
    );
  }
  if (phase.kind === "confirm" && chosen) {
    const what = contentsSentence(chosen);
    return (
      <div data-testid="settings-reseed-confirm-step" className="rounded-md border border-err bg-err-soft p-4 grid gap-3">
        <p className="text-md text-text m-0">
          This replaces your study data with <strong>{chosen.label}</strong>{what ? `: ${what}` : ""}. Your
          account, profile and settings stay.
        </p>
        <div className="flex flex-wrap gap-2 justify-end">
          <Button data-testid="settings-reseed-cancel" onClick={onReset}>Cancel</Button>
          <Button variant="danger" data-testid="settings-reseed-confirm" disabled={starting} onClick={onStart}>
            {starting ? "Starting…" : "Replace my study data"}
          </Button>
        </div>
      </div>
    );
  }
  return (
    <>
      <SeedSourcePicker sources={sources} value={value} onChange={onValue} label="Sample data" testid="settings-reseed-source" />
      <div>
        <Button data-testid="settings-reseed-start" disabled={!chosen} onClick={onReview}>
          {chosen ? `Reseed with ${chosen.label}…` : "Reseed…"}
        </Button>
      </div>
    </>
  );
}
