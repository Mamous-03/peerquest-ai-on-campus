"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { FormattedSolution, RewardOverlay } from "@/components/RewardOverlay";
import {
  requestHint,
  startSession,
  submitPin,
  submitPushback,
  submitVerify,
  type HintStep,
  type PeerResponse,
  type PublicChapter,
  type PushbackOption,
  type PushbackResponse,
  type SessionState,
  type SimpleMission,
  type SimpleWeek,
  type VerifierResult,
} from "@/lib/api";
import { usePeerQuest } from "@/lib/peerquest";

function parseIntArray(raw: string): number[] | null {
  const parts = raw
    .split(/[,\s]+/)
    .map((p) => p.trim())
    .filter(Boolean);
  if (parts.length === 0) return null;
  const nums: number[] = [];
  for (const part of parts) {
    if (!/^-?\d+$/.test(part)) return null;
    nums.push(Number(part));
  }
  return nums;
}

export function BugHuntMission({
  week,
  missionOverride,
}: {
  week: SimpleWeek;
  missionOverride?: SimpleMission;
}) {
  const { learnerId, refreshAll } = usePeerQuest();
  const activeChapterId = missionOverride?.chapter_id ?? week.chapter_id;
  const isDrill = Boolean(missionOverride);
  const activeMissionKey = isDrill ? "m4_drill" : "m2";

  const [booting, setBooting] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [session, setSession] = useState<SessionState | null>(null);
  const [chapter, setChapter] = useState<PublicChapter | null>(null);
  const [peerMsg, setPeerMsg] = useState<PeerResponse | null>(null);

  const [selectedLine, setSelectedLine] = useState<number>(3);
  const [conceptTool, setConceptTool] = useState<string>("");
  const [pinReason, setPinReason] = useState<string>("");
  const [lastWrongPinLine, setLastWrongPinLine] = useState<number | null>(null);

  const [showCustomInput, setShowCustomInput] = useState(false);
  const [arrayInput, setArrayInput] = useState<string>("5");
  const [targetInput, setTargetInput] = useState<string>("5");
  const [verifierResult, setVerifierResult] = useState<VerifierResult | null>(null);
  const [guardrailBlocked, setGuardrailBlocked] = useState(false);

  const [pushbackExcuse, setPushbackExcuse] = useState<string | null>(null);
  const [pushbackOptions, setPushbackOptions] = useState<PushbackOption[]>([]);
  const [customDefense, setCustomDefense] = useState<string>("");
  const [pushbackResp, setPushbackResp] = useState<PushbackResponse | null>(null);

  const [hintsOpen, setHintsOpen] = useState(false);
  const [revealedHints, setRevealedHints] = useState<HintStep[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [rewardOpen, setRewardOpen] = useState(false);
  const [revealedSolution, setRevealedSolution] = useState<string | null>(null);
  const [mistakeCount, setMistakeCount] = useState<number>(missionOverride?.mistake_count ?? week.missions[1]?.mistake_count ?? 0);
  const [lastDistance, setLastDistance] = useState<number | undefined>(undefined);

  const baselineMistakes = missionOverride?.mistake_count ?? week.missions[1]?.mistake_count ?? 0;

  useEffect(() => {
    setMistakeCount(baselineMistakes);
  }, [week.week_id, week.chapter_id, week.regeneration_count, baselineMistakes]);

  const launchFresh = useCallback(async () => {
    setBooting(true);
    setErrorMsg(null);
    setVerifierResult(null);
    setGuardrailBlocked(false);
    setPushbackExcuse(null);
    setPushbackOptions([]);
    setPushbackResp(null);
    setRevealedHints([]);
    setCustomDefense("");
    setLastWrongPinLine(null);
    setRewardOpen(false);
    setRevealedSolution(null);
    try {
      const res = await startSession({
        learner_id: learnerId,
        chapter_id: activeChapterId,
        week_id: week.week_id,
        mission_key: activeMissionKey,
      });
      try {
        sessionStorage.setItem(
          `pq-sess-${learnerId}-${week.week_id}-${activeChapterId}`,
          res.session.session_id,
        );
        if (!isDrill) {
          sessionStorage.setItem(`pq-sess-${learnerId}-${week.week_id}`, res.session.session_id);
        }
      } catch {
        // Ignore storage unavailability.
      }
      setSession(res.session);
      setChapter(res.chapter);
      setConceptTool(res.chapter.concept_tools[0] ?? "Boundary / Termination");
      setPinReason("");
      const defaultBreak =
        res.chapter.presets.find((p) => p.expected_to_break) ?? res.chapter.presets[0];
      if (defaultBreak) {
        setArrayInput(defaultBreak.array.join(", "));
        setTargetInput(
          defaultBreak.target !== null && defaultBreak.target !== undefined
            ? String(defaultBreak.target)
            : "",
        );
      }
      setSelectedLine(1);
      setPeerMsg({
        message: res.alex_message,
        stance: "confident",
        conviction_pct: res.session.conviction_pct,
        conceded: false,
        guardrail_note: "Click the buggy line on the left and drop a Red Pin.",
      });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not start Mission 2.");
    } finally {
      setBooting(false);
    }
  }, [learnerId, activeChapterId, activeMissionKey, isDrill, week.week_id, week.regeneration_count]);

  useEffect(() => {
    void launchFresh();
  }, [launchFresh]);

  const twoPresets = useMemo(() => {
    if (!chapter) return [];
    const passPreset = chapter.presets.find((p) => !p.expected_to_break);
    const breakPreset = chapter.presets.find((p) => p.expected_to_break);
    return [passPreset, breakPreset].filter((p): p is NonNullable<typeof p> => Boolean(p));
  }, [chapter]);

  const activeStep: 1 | 2 | 3 | 4 = !session
    ? 1
    : session.room_unlocked
      ? 4
      : session.counterexample_broken
        ? 3
        : session.pin_verified
          ? 2
          : 1;

  async function handleHint() {
    if (!session) return;
    setHintsOpen(true);
    if (revealedHints.length >= (chapter?.total_hints ?? 3)) return;
    setBusy("hint");
    try {
      const res = await requestHint({ session_id: session.session_id });
      setSession(res.session);
      setRevealedHints(res.revealed_hints);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not load hint.");
    } finally {
      setBusy(null);
    }
  }

  async function handlePinSubmit(event: FormEvent) {
    event.preventDefault();
    if (!session) return;
    const cleanReason = pinReason.trim();
    if (!cleanReason) {
      setErrorMsg("Write one short sentence explaining why this line fails.");
      return;
    }
    setBusy("pin");
    setErrorMsg(null);
    try {
      const res = await submitPin({
        session_id: session.session_id,
        line_number: selectedLine,
        concept_tool: conceptTool,
        reason: cleanReason,
        demo_mode: false,
      });
      setSession(res.session);
      setPeerMsg(res.peer_response);
      setLastWrongPinLine(res.pin_correct ? null : selectedLine);
      setMistakeCount(res.mistake_count ?? 0);
      setLastDistance(res.monster_distance);
      if (res.solution_revealed) {
        setRevealedSolution(res.solution_summary ?? res.peer_response.message);
        if (!res.monster_caught) {
          setRewardOpen(true);
        }
      }
      await refreshAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Pin check failed.");
    } finally {
      setBusy(null);
    }
  }

  async function handleVerify(overrideArr?: number[], overrideTarget?: number | null) {
    if (!session || !chapter) return;
    const arr = overrideArr ?? parseIntArray(arrayInput);
    if (!arr) {
      setErrorMsg("Enter integers separated by commas, such as 5 or 3, 1, 2.");
      return;
    }
    const targetVal =
      overrideTarget !== undefined
        ? overrideTarget
        : chapter.requires_target
          ? Number(targetInput.trim())
          : null;
    if (chapter.requires_target && (targetVal === null || !Number.isInteger(targetVal))) {
      setErrorMsg("Enter a valid integer target.");
      return;
    }

    setBusy("verify");
    setErrorMsg(null);
    try {
      const res = await submitVerify({
        session_id: session.session_id,
        array: arr,
        target: targetVal,
        demo_mode: false,
      });
      setSession(res.session);
      setVerifierResult(res.verifier_result);
      setGuardrailBlocked(res.guardrail_blocked_concession);
      setMistakeCount(res.mistake_count ?? mistakeCount);
      setLastDistance(res.monster_distance);
      if (res.pushback_triggered) {
        setPushbackExcuse(res.pushback_excuse ?? null);
        setPushbackOptions(res.pushback_options);
      }
      if (res.solution_revealed) {
        setRevealedSolution(res.solution_summary ?? res.peer_response.message);
        if (!res.monster_caught) {
          setRewardOpen(true);
        }
      }
      setPeerMsg(res.peer_response);
      await refreshAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Verifier check failed.");
    } finally {
      setBusy(null);
    }
  }

  async function handleDefend(opt: PushbackOption) {
    if (!session) return;
    setBusy("pushback");
    setErrorMsg(null);
    try {
      const res = await submitPushback({
        session_id: session.session_id,
        action: opt.action,
        student_response: customDefense.trim() || opt.sample_reply,
        demo_mode: false,
      });
      setSession(res.session);
      setPushbackResp(res);
      setPeerMsg(res.peer_response);
      setMistakeCount(res.mistake_count ?? mistakeCount);
      setLastDistance(res.monster_distance);
      if (res.solution_revealed) {
        setRevealedSolution(res.solution_summary ?? res.peer_response.message);
      }
      if ((res.room_unlocked || res.solution_revealed) && !res.monster_caught) {
        setRewardOpen(true);
      }
      await refreshAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Defense submission failed.");
    } finally {
      setBusy(null);
    }
  }

  if (booting && !session) {
    return (
      <div className="card">
        <p className="muted">Starting code review session with Alex...</p>
      </div>
    );
  }

  if (!session || !chapter) {
    return (
      <div className="card stack">
        <h2>Could not start Mission 2</h2>
        {errorMsg ? <div className="alert alert-danger">{errorMsg}</div> : null}
        <button type="button" className="btn btn-navy" onClick={() => void launchFresh()}>
          Try Again
        </button>
      </div>
    );
  }

  const mainPushbackOptions = pushbackOptions.filter(
    (opt) => opt.action === "hold_firm" || opt.action === "fold_to_peer",
  );

  return (
    <>
      <div className="workspace-grid">
      {/* Left: Alex's Code + Collapsible Hints */}
      <section className="card-navy">
        <div className="spread">
          <div>
            <h2>Alex&apos;s Code Draft</h2>
            <p className="muted" style={{ fontSize: "0.88rem" }}>
              {chapter.goal}
            </p>
          </div>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            onClick={() => void handleHint()}
            disabled={busy === "hint"}
          >
            Hint ({revealedHints.length}/{chapter.total_hints})
          </button>
        </div>

        <div className="code-box" role="group" aria-label="Clickable code lines">
          {session.code_lines.map((lineText, idx) => {
            const ln = idx + 1;
            const isPinned = session.pinned_line === ln;
            const isSelected = selectedLine === ln;
            const isFixed = session.code_fixed && isPinned;
            const cls = `code-row${isFixed ? " is-fixed" : isPinned ? " is-pinned" : isSelected ? " is-selected" : ""}`;

            return (
              <button
                key={`${ln}-${lineText}`}
                type="button"
                className={cls}
                disabled={session.pin_verified}
                onClick={() => setSelectedLine(ln)}
              >
                <span className="code-num">{ln}</span>
                <span className="code-text">{lineText}</span>
                <span>
                  {isFixed ? (
                    <span className="badge badge-green">FIXED</span>
                  ) : isPinned ? (
                    <span className="badge badge-danger">PIN</span>
                  ) : isSelected && !session.pin_verified ? (
                    <span className="badge badge-warn">Line {ln}</span>
                  ) : null}
                </span>
              </button>
            );
          })}
        </div>

        {hintsOpen && revealedHints.length > 0 ? (
          <div className="card-soft" style={{ color: "var(--navy)" }}>
            <div className="spread">
              <strong>Hint Ladder</strong>
              <button
                type="button"
                className="btn btn-outline btn-sm"
                onClick={() => setHintsOpen(false)}
              >
                Hide
              </button>
            </div>
            {revealedHints.map((h) => (
              <div key={h.step} style={{ fontSize: "0.88rem" }}>
                <strong>
                  {h.step}. {h.title}:
                </strong>{" "}
                {h.text}
              </div>
            ))}
          </div>
        ) : null}

        <div className="row" style={{ justifyContent: "space-between" }}>
          <span className="muted" style={{ fontSize: "0.84rem" }}>
            Click a line above to inspect it.
          </span>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            onClick={() => void launchFresh()}
          >
            Restart Code Check
          </button>
        </div>
      </section>

      {/* Right: Single Active Step */}
      <section className="card">
        <div className="spread">
          <h2>{isDrill ? "Weakness Drill Step" : "Your Step"}</h2>
          <div className="row" style={{ gap: 6 }}>
            {mistakeCount > 0 && activeStep < 4 ? (
              <span className="badge badge-warn">Mistakes: {mistakeCount} / 3</span>
            ) : null}
            <span
              className={`badge ${session.conviction_pct === 0 ? "badge-pass" : "badge-warn"}`}
            >
              Alex Conviction: {session.conviction_pct}%
            </span>
          </div>
        </div>

        {(isDrill || week.adaptation_mode === "regenerate_week") && week.weakness_focus_note ? (
          <div className="alert alert-warn" style={{ fontSize: "0.88rem" }}>
            <strong>Dreamer Focus:</strong> {week.weakness_focus_note}
          </div>
        ) : null}

        <div className="step-strip">
          <div className={`step-pill ${activeStep === 1 ? "is-now" : activeStep > 1 ? "is-done" : ""}`}>
            1. Pin Bug
          </div>
          <div className={`step-pill ${activeStep === 2 ? "is-now" : activeStep > 2 ? "is-done" : ""}`}>
            2. Run Test
          </div>
          <div className={`step-pill ${activeStep === 3 ? "is-now" : activeStep > 3 ? "is-done" : ""}`}>
            3. Defend
          </div>
        </div>

        {peerMsg ? (
          <div className="bubble bubble-alex" style={{ maxWidth: "100%" }}>
            <strong>Alex says:</strong> <FormattedSolution text={peerMsg.message} />
          </div>
        ) : null}

        {activeStep === 1 && lastWrongPinLine !== null ? (
          <div className="alert alert-warn" role="status">
            <strong>Alex still thinks Line {lastWrongPinLine} looks fine.</strong> Inspect the code
            on the left and move your Red Pin to another line to unlock Step 2.
          </div>
        ) : null}

        {errorMsg ? <div className="alert alert-danger">{errorMsg}</div> : null}

        {/* STEP 1: PIN LINE */}
        {activeStep === 1 ? (
          <form className="stack" onSubmit={handlePinSubmit}>
            <div className="spread">
              <strong>Selected Line {selectedLine}</strong>
              {chapter.quick_reasons?.strong ? (
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={() => {
                    const sampleLineMap: Record<string, number> = {
                      min_heap_sift_down: 9,
                      min_heap_sift_up: 3,
                      min_heap_leaf_bound: 6,
                      bst_locate: 5,
                      bst_locate_leaf: 9,
                      bst_locate_split: 6,
                      hash_linear_probing: 7,
                      hash_linear_probing_wrap: 11,
                      hash_linear_probing_steps: 4,
                      insertion_sort: 4,
                      binary_search_first_occurrence: 7,
                    };
                    const sampleToolMap: Record<string, string> = {
                      binary_search_first_occurrence: "Loop Invariant",
                      bst_locate_split: "Loop Invariant",
                      hash_linear_probing: "Logic / Comparison",
                      bst_locate_leaf: "Logic / Comparison",
                      hash_linear_probing_wrap: "Wrong Formula",
                    };
                    setSelectedLine(sampleLineMap[chapter.algorithm] ?? 3);
                    setConceptTool(sampleToolMap[chapter.algorithm] ?? "Boundary / Termination");
                    setPinReason(chapter.quick_reasons.strong);
                  }}
                >
                  Fill sample answer
                </button>
              ) : null}
            </div>

            <div className="row" role="group" aria-label="Concept tags">
              {chapter.concept_tools.map((tool) => (
                <button
                  key={tool}
                  type="button"
                  className={`tag-btn ${conceptTool === tool ? "is-selected" : ""}`}
                  onClick={() => setConceptTool(tool)}
                >
                  {tool}
                </button>
              ))}
            </div>

            <label className="stack" style={{ gap: 6 }}>
              <strong>Why does Line {selectedLine} fail?</strong>
              <textarea
                rows={2}
                value={pinReason}
                onChange={(e) => setPinReason(e.target.value)}
                placeholder="Write one short sentence explaining why this line fails..."
              />
            </label>

            <button type="submit" className="btn btn-green" disabled={busy === "pin"}>
              {busy === "pin" ? "Checking Pin..." : `Drop Red Pin on Line ${selectedLine}`}
            </button>
          </form>
        ) : null}

        {/* STEP 2: RUN TEST COUNTEREXAMPLE */}
        {activeStep === 2 ? (
          <div className="stack">
            <div className="card-dashed">
              <strong>Guardrail Active</strong>
              <span className="muted" style={{ fontSize: "0.88rem" }}>
                Alex will not agree until Python confirms a test input breaks Alex&apos;s code.
              </span>
            </div>

            <div className="stack" style={{ gap: 8 }}>
              <strong>Pick a quick test preset:</strong>
              {twoPresets.map((preset) => (
                <button
                  key={preset.label}
                  type="button"
                  className="option-btn"
                  disabled={busy === "verify"}
                  onClick={() => void handleVerify(preset.array, preset.target ?? null)}
                >
                  <div className="spread" style={{ width: "100%" }}>
                    <strong>{preset.label}</strong>
                    <span className={`badge ${preset.expected_to_break ? "badge-green" : ""}`}>
                      {preset.expected_to_break ? "Test Edge Case" : "Normal Case"}
                    </span>
                  </div>
                </button>
              ))}
            </div>

            <div>
              <button
                type="button"
                className="btn btn-outline btn-sm"
                onClick={() => setShowCustomInput((v) => !v)}
              >
                {showCustomInput ? "Hide custom input" : "Use custom input"}
              </button>
            </div>

            {showCustomInput ? (
              <div className="stack" style={{ gap: 10 }}>
                <div className={chapter.requires_target ? "two-col" : "stack"}>
                  <label className="stack" style={{ gap: 4 }}>
                    <strong>List (comma separated)</strong>
                    <input
                      type="text"
                      value={arrayInput}
                      onChange={(e) => setArrayInput(e.target.value)}
                    />
                  </label>
                  {chapter.requires_target ? (
                    <label className="stack" style={{ gap: 4 }}>
                      <strong>Target</strong>
                      <input
                        type="text"
                        value={targetInput}
                        onChange={(e) => setTargetInput(e.target.value)}
                      />
                    </label>
                  ) : null}
                </div>
                <button
                  type="button"
                  className="btn btn-navy"
                  disabled={busy === "verify"}
                  onClick={() => void handleVerify()}
                >
                  {busy === "verify" ? "Running Python..." : "Run Custom Input"}
                </button>
              </div>
            ) : null}

            {verifierResult && !verifierResult.bug_confirmed ? (
              <div className="alert alert-warn">
                <strong>
                  {guardrailBlocked ? "Alex Is Not Convinced Yet: " : "Test Result: "}
                </strong>
                {verifierResult.error
                  ? verifierResult.error
                  : `Your input returned ${verifierResult.actual_text}, which matches the expected answer (${verifierResult.expected_text}). Try a trickier edge case that breaks Alex's code!`}
              </div>
            ) : null}
          </div>
        ) : null}

        {/* STEP 3: DEFEND AGAINST PUSHBACK */}
        {activeStep === 3 ? (
          <div className="stack">
            {verifierResult ? (
              <div className="alert alert-pass">
                <strong>Bug Confirmed in Python:</strong> Alex&apos;s code returned{" "}
                <code>{verifierResult.actual_text}</code> instead of{" "}
                <code>{verifierResult.expected_text}</code>.
              </div>
            ) : null}

            {pushbackExcuse ? (
              <div className="card-dashed">
                <strong>Alex pushes back:</strong>
                <span>{pushbackExcuse}</span>
              </div>
            ) : null}

            <label className="stack" style={{ gap: 6 }}>
              <strong>Optional own explanation</strong>
              <textarea
                rows={2}
                value={customDefense}
                onChange={(e) => setCustomDefense(e.target.value)}
                placeholder="Write your defense or click a reply card below..."
              />
            </label>

            <div className="stack" style={{ gap: 8 }}>
              {mainPushbackOptions.map((opt) => (
                <button
                  key={opt.action}
                  type="button"
                  className="option-btn"
                  disabled={busy === "pushback"}
                  onClick={() => void handleDefend(opt)}
                >
                  <div className="spread" style={{ width: "100%" }}>
                    <strong>{opt.title}</strong>
                    <span
                      className={`badge ${opt.action === "hold_firm" ? "badge-green" : "badge-danger"}`}
                    >
                      {opt.action === "hold_firm" ? "Hold Firm" : "Fold to Alex"}
                    </span>
                  </div>
                  <span className="muted" style={{ fontSize: "0.86rem" }}>
                    {opt.sample_reply}
                  </span>
                </button>
              ))}
            </div>

            {pushbackResp && !pushbackResp.room_unlocked ? (
              <div className="alert alert-danger stack" style={{ gap: 8 }}>
                <span>
                  <strong>Don&apos;t Give In:</strong> Alex&apos;s excuse sounds convincing, but
                  Python already proved the bug! Click <strong>Hold Firm</strong> above to keep
                  the fix and unlock {isDrill ? "the next Vault Wing" : "Door 3"}.
                </span>
              </div>
            ) : null}
          </div>
        ) : null}

        {/* STEP 4: COMPLETED */}
        {activeStep === 4 ? (
          <div className="stack">
            {revealedSolution ? (
              <div className="solution-box" style={{ textAlign: "left" }}>
                <strong>Good Luck Next Time! — How to Fix This Bug</strong>
                <FormattedSolution text={revealedSolution} />
              </div>
            ) : (
              <div className="alert alert-pass">
                <strong>{isDrill ? "Door 4 Weakness Drill Cleared!" : "Door 2 Cleared!"}</strong>{" "}
                Alex updated the code and Python confirmed the fix passes.
              </div>
            )}
            {pushbackResp?.recheck_result ? (
              <div className="card-soft">
                <strong>Python Re-check Passed</strong>
                <span className="muted">
                  Output: <code>{pushbackResp.recheck_result.actual_text}</code> == Expected:{" "}
                  <code>{pushbackResp.recheck_result.expected_text}</code>
                </span>
              </div>
            ) : null}
            {isDrill ? (
              <div className="row">
                <Link
                  href={`/week/${pushbackResp?.week_unlocked_next ?? week.week_id}`}
                  className="btn btn-green"
                >
                  {pushbackResp?.week_unlocked_next
                    ? "Enter Next Vault Wing →"
                    : "Back to Wing Overview →"}
                </Link>
                <Link href="/" className="btn btn-outline">
                  Escape Map
                </Link>
              </div>
            ) : (
              <Link
                href={`/week/${week.week_id}/mission/3`}
                className="btn btn-green btn-block"
              >
                Next: Door 3 (Teach &amp; Plan) &rarr;
              </Link>
            )}
          </div>
        ) : null}
      </section>
      </div>
      <RewardOverlay
        open={rewardOpen}
        variant={
          revealedSolution
            ? "auto_advance"
            : isDrill
              ? "week"
              : "mission"
        }
        title={
          revealedSolution
            ? "Good Luck Next Time!"
            : isDrill
              ? pushbackResp?.week_unlocked_next
                ? "Wing Cleared · Next Wing Unlocked!"
                : "Hound Ambush Defeated!"
              : "Door 2 Cleared!"
        }
        subtitle={
          revealedSolution
            ? "After 3 tries, here is the exact bug and fix so you can keep moving forward."
            : isDrill
              ? pushbackResp?.week_unlocked_next
                ? "You caught Alex's bug and unlocked the next Vault Wing."
                : "You solved the weakness drill and pushed the Glitch Hound back."
              : "You caught Alex's bug, proved it in Python, and held firm. Door 3 is now unlocked!"
        }
        badgeText={
          revealedSolution
            ? "Solution Shown · Unlocked"
            : isDrill
              ? "Ambush Cleared · +18m"
              : "Door 2 Unlocked · +18m"
        }
        solutionBox={revealedSolution}
        monsterDistance={pushbackResp?.monster_distance ?? lastDistance}
        ctaLabel={
          revealedSolution
            ? isDrill
              ? "Back to Wing Overview →"
              : "Move to Door 3 (Teach & Plan) →"
            : isDrill
              ? pushbackResp?.week_unlocked_next
                ? "Enter Next Vault Wing →"
                : "Back to Wing Overview →"
              : "Enter Door 3: Teach & Plan →"
        }
        ctaHref={
          isDrill
            ? `/week/${pushbackResp?.week_unlocked_next ?? week.week_id}`
            : `/week/${week.week_id}/mission/3`
        }
        onClose={() => setRewardOpen(false)}
      />
    </>
  );
}
