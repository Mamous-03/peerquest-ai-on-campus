"use client";

import { useEffect, useState, type FormEvent } from "react";
import { FormattedSolution } from "@/components/RewardOverlay";
import { submitEscapeChallenge, type EscapeSubmitResponse } from "@/lib/api";
import { usePeerQuest } from "@/lib/peerquest";

export function MonsterCaughtModal() {
  const { learnerId, weeksData, resetting, resetDemo, refreshAll } = usePeerQuest();
  const challenge = weeksData?.escape_challenge ?? null;
  const isCaught = Boolean(weeksData?.monster_caught && challenge);

  const [selectedId, setSelectedId] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<EscapeSubmitResponse | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [escapedBanner, setEscapedBanner] = useState<EscapeSubmitResponse | null>(null);

  useEffect(() => {
    if (challenge?.options?.length) {
      setSelectedId(challenge.options[0].condition_id);
    }
    setResult(null);
    setErrMsg(null);
  }, [challenge?.challenge_id]);

  if (!isCaught && !escapedBanner) {
    return null;
  }

  async function handleEscapeSubmit(event: FormEvent) {
    event.preventDefault();
    if (!challenge || !selectedId) return;
    setSubmitting(true);
    setErrMsg(null);
    try {
      const res = await submitEscapeChallenge(learnerId, {
        challenge_id: challenge.challenge_id,
        selected_condition_id: selectedId,
      });
      setResult(res);
      if (res.escaped) {
        setEscapedBanner(res);
      }
      await refreshAll();
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Could not check escape rule.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="reward-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Glitch Hound Caught You"
    >
      <div className="modal-card caught-modal-card">
        <div className="caught-hero-wrap">
          <img
            src="/story/hound-caught.png"
            alt="The Off-by-One Glitch Hound cornered you inside the Glitch Vault"
            className="caught-hero-img"
          />
          <div className="caught-hero-scrim" />
          <div className="caught-hero-badges">
            <span className={`badge ${escapedBanner ? "badge-pass" : "badge-danger"}`}>
              {escapedBanner ? "Escaped · 35m Lead" : "0m · Caught by Glitch Hound!"}
            </span>
            {challenge ? (
              <span className="badge badge-warn">{challenge.targeted_weakness_label}</span>
            ) : null}
          </div>
        </div>

        {escapedBanner ? (
          <div className="stack" style={{ gap: 12, textAlign: "center", alignItems: "center" }}>
            <div className="reward-burst" style={{ width: 62, height: 62 }} aria-hidden="true">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
                <path d="M20 6 9 17l-5-5" />
              </svg>
            </div>
            <h2>Broke Free! (+35m Lead)</h2>
            <p className="muted" style={{ maxWidth: "44ch" }}>
              {escapedBanner.feedback} Keep solving vault doors carefully to reach the exit!
            </p>
            <button
              type="button"
              className="btn btn-green"
              onClick={() => setEscapedBanner(null)}
            >
              Continue Escaping &rarr;
            </button>
          </div>
        ) : challenge ? (
          <div className="stack" style={{ gap: 12 }}>
            <div>
              <h2>{challenge.title}</h2>
              <p className="muted" style={{ marginTop: 4 }}>
                {challenge.story_prompt}
              </p>
            </div>

            <div className="alert alert-warn" style={{ fontSize: "0.86rem" }}>
              <strong>Why this challenge appeared:</strong> {challenge.weakness_evidence}
            </div>

            <pre className="code-pre">
              {challenge.code_lines.map((line, idx) => (
                <div
                  key={`${idx}-${line}`}
                  className={line.includes("PICK") ? "code-highlight" : undefined}
                >
                  {line}
                </div>
              ))}
            </pre>

            <form className="stack" style={{ gap: 8 }} onSubmit={handleEscapeSubmit}>
              {challenge.options.map((opt) => (
                <button
                  key={opt.condition_id}
                  type="button"
                  className={`option-btn ${selectedId === opt.condition_id ? "is-selected" : ""}`}
                  onClick={() => setSelectedId(opt.condition_id)}
                >
                  <code style={{ fontFamily: "var(--font-mono), monospace", fontSize: "0.9rem" }}>
                    {opt.code}
                  </code>
                </button>
              ))}

              {errMsg ? <div className="alert alert-danger">{errMsg}</div> : null}

              {result && !result.passed ? (
                <div className="stack" style={{ gap: 6 }}>
                  <div className="alert alert-danger" style={{ fontSize: "0.86rem" }}>
                    <strong>Still trapped:</strong>{" "}
                    <FormattedSolution text={result.feedback} />
                  </div>
                  {result.test_results.map((tc) => (
                    <div key={tc.label} className="card-soft" style={{ padding: "10px 12px", gap: 2 }}>
                      <div className="spread">
                        <strong style={{ fontSize: "0.82rem" }}>{tc.label}</strong>
                        <span className={`badge ${tc.passed ? "badge-pass" : "badge-danger"}`}>
                          {tc.passed ? "PASS" : "FAIL"}
                        </span>
                      </div>
                      <span className="muted" style={{ fontSize: "0.8rem" }}>
                        Got <code>{tc.actual_text}</code>, expected <code>{tc.expected_text}</code>
                      </span>
                    </div>
                  ))}
                </div>
              ) : null}

              <div className="spread" style={{ marginTop: 4 }}>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  disabled={resetting}
                  onClick={() => void resetDemo()}
                >
                  {resetting ? "Resetting..." : "Reset Demo"}
                </button>
                <button type="submit" className="btn btn-green" disabled={submitting}>
                  {submitting ? "Checking Python..." : "Run Python Escape Check"}
                </button>
              </div>
            </form>
          </div>
        ) : null}
      </div>
    </div>
  );
}
