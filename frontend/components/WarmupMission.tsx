"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { FormattedSolution, RewardOverlay } from "@/components/RewardOverlay";
import { submitWarmup, type SimpleWeek, type WarmupSubmitResponse } from "@/lib/api";
import { usePeerQuest } from "@/lib/peerquest";

export function WarmupMission({ week }: { week: SimpleWeek }) {
  const { learnerId, refreshAll } = usePeerQuest();
  const firstOptionId = week.warmup_options[0]?.condition_id ?? "";
  const [selectedId, setSelectedId] = useState<string>(firstOptionId);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<WarmupSubmitResponse | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [rewardOpen, setRewardOpen] = useState(false);
  const [revealedSolution, setRevealedSolution] = useState<string | null>(null);

  useEffect(() => {
    setSelectedId(firstOptionId);
    setResult(null);
    setErrMsg(null);
    setRewardOpen(false);
    setRevealedSolution(null);
  }, [week.week_id, week.chapter_id, week.regeneration_count, learnerId, firstOptionId]);

  const isCustomWarmup = Boolean(week.is_custom_warmup);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!selectedId) return;
    setSubmitting(true);
    setErrMsg(null);
    try {
      const res = await submitWarmup(week.week_id, {
        learner_id: learnerId,
        selected_condition_id: selectedId,
      });
      setResult(res);
      if (res.solution_revealed) {
        setRevealedSolution(res.solution_summary ?? res.feedback);
      }
      if ((res.passed || res.solution_revealed) && !res.monster_caught) {
        setRewardOpen(true);
      }
      await refreshAll();
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Could not check answer.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <div className="workspace-grid">
      <section className="card-navy">
        <div className="spread">
          <h2>{isCustomWarmup ? "Core Rule Snippet" : "Code Snippet"}</h2>
          <span className="badge badge-green">
            {isCustomWarmup ? "Rule Check" : "Python Check"}
          </span>
        </div>
        <p className="muted">{week.warmup_prompt}</p>
        <pre className="code-pre">
          {week.warmup_code_lines.map((line, idx) => (
            <div
              key={`${idx}-${line}`}
              className={line.includes("PICK") ? "code-highlight" : undefined}
            >
              {line}
            </div>
          ))}
        </pre>

        <div className="card-soft" style={{ color: "var(--navy)" }}>
          <strong>{isCustomWarmup ? "3 Quick Checks" : "3 Edge-Case Tests"}</strong>
          <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
            {week.warmup_tests.map((desc) => (
              <li key={desc} style={{ fontSize: "0.88rem" }}>
                {desc}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="card">
        <div className="spread">
          <h2>Pick the Safe Rule</h2>
          {(result?.mistake_count ?? week.missions[0]?.mistake_count ?? 0) > 0 && !result?.passed ? (
            <span className="badge badge-warn">
              Mistakes: {result?.mistake_count ?? week.missions[0]?.mistake_count ?? 0} / 3
            </span>
          ) : null}
        </div>
        <p className="muted">
          {isCustomWarmup
            ? "Choose one rule below and verify it."
            : "Choose one line below and test it in Python."}
        </p>

        {week.adaptation_mode === "regenerate_week" && week.weakness_focus_note ? (
          <div className="alert alert-warn" style={{ fontSize: "0.88rem" }}>
            <strong>Weakness Focus:</strong>{" "}
            <FormattedSolution text={week.weakness_focus_note} />
          </div>
        ) : null}

        <form className="stack" onSubmit={handleSubmit}>
          {week.warmup_options.map((opt) => (
            <button
              key={opt.condition_id}
              type="button"
              className={`option-btn ${selectedId === opt.condition_id ? "is-selected" : ""}`}
              onClick={() => setSelectedId(opt.condition_id)}
            >
              <code style={{ fontFamily: "var(--font-mono), monospace", fontSize: "0.92rem" }}>
                {opt.code}
              </code>
            </button>
          ))}

          {errMsg ? <div className="alert alert-danger">{errMsg}</div> : null}

          <button type="submit" className="btn btn-green" disabled={submitting}>
            {submitting
              ? "Checking Rule..."
              : isCustomWarmup
                ? "Run Rule Checks"
                : "Run Python Tests"}
          </button>
        </form>

        {result ? (
          <div className="stack">
            <div className={`alert ${result.passed ? "alert-pass" : "alert-warn"}`}>
              <strong>{result.passed ? "Passed: " : "Why that missed: "}</strong>
              <FormattedSolution text={result.feedback} />
            </div>

            {result.test_results.map((tc) => (
              <div key={tc.label} className="card-soft" style={{ gap: 4 }}>
                <div className="spread">
                  <strong style={{ fontSize: "0.88rem" }}>{tc.label}</strong>
                  <span className={`badge ${tc.passed ? "badge-pass" : "badge-danger"}`}>
                    {tc.passed ? "PASS" : "FAIL"}
                  </span>
                </div>
                <span className="muted" style={{ fontSize: "0.84rem" }}>
                  Got <code>{tc.actual_text}</code>, expected <code>{tc.expected_text}</code>
                </span>
              </div>
            ))}

            {result.passed ? (
              <Link
                href={`/week/${week.week_id}/mission/2`}
                className="btn btn-navy btn-block"
              >
                Next: Door 2 (Catch Alex&apos;s Bug) &rarr;
              </Link>
            ) : result.solution_revealed ? (
              <div className="stack" style={{ gap: 10 }}>
                <div className="solution-box" style={{ textAlign: "left" }}>
                  <strong>Good Luck Next Time! — How to Solve This</strong>
                  <FormattedSolution
                    text={revealedSolution ?? result.solution_summary ?? ""}
                  />
                </div>
                <Link
                  href={`/week/${week.week_id}/mission/2`}
                  className="btn btn-green btn-block"
                >
                  Move to Door 2 (Catch Alex&apos;s Bug) &rarr;
                </Link>
              </div>
            ) : null}
          </div>
        ) : null}
      </section>
      </div>
      <RewardOverlay
        open={rewardOpen}
        variant={revealedSolution && !result?.passed ? "auto_advance" : "mission"}
        title={
          revealedSolution && !result?.passed
            ? "Good Luck Next Time!"
            : "Door 1 Unlocked!"
        }
        subtitle={
          revealedSolution && !result?.passed
            ? "After 3 tries, here is the right rule and why it works so you can move forward."
            : "Your rule passed all checks and pushed the Glitch Hound back. Door 2 is now open!"
        }
        badgeText={
          revealedSolution && !result?.passed
            ? "Solution Shown · Door 2 Open"
            : "Door 1 Cleared · +12m"
        }
        solutionBox={revealedSolution && !result?.passed ? revealedSolution : null}
        monsterDistance={result?.monster_distance}
        ctaLabel={
          revealedSolution && !result?.passed
            ? "Move to Door 2 →"
            : "Enter Door 2: Catch Alex's Bug →"
        }
        ctaHref={`/week/${week.week_id}/mission/2`}
        onClose={() => setRewardOpen(false)}
      />
    </>
  );
}
