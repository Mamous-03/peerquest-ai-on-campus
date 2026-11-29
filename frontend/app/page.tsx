"use client";

import Link from "next/link";
import { useState } from "react";
import { ChaseHud } from "@/components/ChaseHud";
import { UploadSlidesModal } from "@/components/UploadSlidesModal";
import { usePeerQuest } from "@/lib/peerquest";

export default function HomePage() {
  const { weeksData, loading } = usePeerQuest();
  const [uploadOpen, setUploadOpen] = useState(false);

  const weeks = weeksData?.weeks ?? [];
  const recommendedId = weeksData?.recommended_week_id ?? "week_6";
  const storylineTitle = weeksData?.storyline_title ?? "Escape the Glitch Vault";
  const monsterName = weeksData?.monster_name ?? "The Off-by-One Glitch Hound";
  const monsterDistance = weeksData?.monster_distance ?? 65;
  const monsterCaught = Boolean(weeksData?.monster_caught || monsterDistance === 0);
  const escapedVault = Boolean(weeksData?.escaped_vault);

  return (
    <div className="stack" style={{ gap: 20 }}>
      <section className="quest-hero" aria-label="Storyline and vault chase">
        <div className="quest-hero-split">
          <header className="page-head" style={{ alignItems: "flex-start" }}>
            <div>
              <span className="badge badge-green">Story Mode</span>
              <h1 style={{ marginTop: 8 }}>
                <em className="quest-title-accent">{storylineTitle}</em>
              </h1>
              <p className="page-sub">
                Clear all 3 vault doors in a wing to unlock the next wing and stay ahead of{" "}
                {monsterName}.
              </p>
              <div style={{ marginTop: 14 }}>
                <button
                  type="button"
                  className="btn btn-green"
                  onClick={() => setUploadOpen(true)}
                >
                  + Add Week from Slides
                </button>
              </div>
            </div>
          </header>

          <div className="week-hero-media">
            <img
              src="/story/hero-vault-chase.png"
              alt="The Off-by-One Glitch Hound charging through the Glitch Vault"
              className="week-hero-img"
            />
          </div>
        </div>

        <ChaseHud
          monsterName={monsterName}
          monsterDistance={monsterDistance}
          escapedVault={escapedVault}
          monsterCaught={monsterCaught}
        />
      </section>

      {loading && weeks.length === 0 ? (
        <div className="card">
          <p className="muted">Loading study weeks...</p>
        </div>
      ) : (
        <section className="weeks-grid" aria-label="All study weeks">
          {weeks.map((week) => {
            const pct = Math.round((week.completed_count / week.total_missions) * 100);
            const isRecommended = week.week_id === recommendedId;
            const isDone = week.completed_count === week.total_missions;
            const isLocked = Boolean(week.locked);
            const loggedMistakes = (week.week_weaknesses ?? []).reduce(
              (sum, entry) => sum + entry.count,
              0,
            );

            return (
              <article
                key={week.week_id}
                className={`card card-fill ${isLocked ? "is-locked" : ""}`}
              >
                <div className="week-art-wrap">
                  <img
                    src={week.story_image ?? "/story/week-6-heap-spire.png"}
                    alt={week.story_image_alt ?? week.title}
                    className="week-art-img"
                  />
                  <div className="week-art-scrim" />
                  <div className="week-art-badges">
                    <span className="badge">
                      {week.vault_wing ? week.vault_wing : `Week ${week.week_number}`}
                    </span>
                    <div className="row" style={{ gap: 6 }}>
                      {week.pending_regeneration ? (
                        <span className="badge badge-danger" style={{ gap: 4 }}>
                          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                            <path d="M18 6 6 18" />
                            <path d="m6 6 12 12" />
                          </svg>
                          Needs Regen
                        </span>
                      ) : week.adaptation_mode === "add_alex_drill" ? (
                        <span className="badge badge-warn">+1 Weakness Drill</span>
                      ) : week.adaptation_mode === "regenerate_week" ? (
                        <span className="badge badge-danger">
                          Weakness Focus · Round {(week.regeneration_count ?? 0) + 1}
                        </span>
                      ) : null}
                      {isLocked ? (
                        <span className="badge badge-warn">Locked</span>
                      ) : isDone ? (
                        <span className="badge badge-pass">Cleared</span>
                      ) : isRecommended ? (
                        <span className="badge badge-green">Recommended</span>
                      ) : (
                        <span className="badge">Unlocked</span>
                      )}
                    </div>
                  </div>
                </div>

                <div>
                  <h2>{week.title}</h2>
                  {week.story_quest ? (
                    <p style={{ marginTop: 6, fontSize: "0.9rem", color: "#e9d5ff", fontWeight: 600 }}>
                      {week.story_quest}
                    </p>
                  ) : null}
                  <p className="muted" style={{ marginTop: 6 }}>
                    {week.summary}
                  </p>
                </div>

                {loggedMistakes > 0 ? (
                  <div className="row" style={{ gap: 6 }}>
                    <span className="badge badge-warn">
                      {loggedMistakes} logged mistake{loggedMistakes === 1 ? "" : "s"}
                    </span>
                  </div>
                ) : null}

                <div className="stack" style={{ gap: 6 }}>
                  <div className="spread" style={{ fontSize: "0.86rem" }}>
                    <span className="muted">{week.topic}</span>
                    <strong>
                      {week.completed_count} / {week.total_missions} doors
                    </strong>
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${pct}%` }} />
                  </div>
                </div>

                <div className="card-footer-action">
                  {isLocked ? (
                    <div className="stack" style={{ gap: 8 }}>
                      <button
                        type="button"
                        className="btn btn-outline btn-block"
                        disabled
                      >
                        Locked · Complete Prior Wing
                      </button>
                      {week.unlock_hint ? (
                        <p className="muted" style={{ fontSize: "0.82rem", textAlign: "center" }}>
                          {week.unlock_hint}
                        </p>
                      ) : null}
                    </div>
                  ) : (
                    <Link
                      href={`/week/${week.week_id}`}
                      className={`btn btn-block ${isRecommended ? "btn-green" : "btn-navy"}`}
                    >
                      {week.completed_count > 0
                        ? "Continue Wing Doors"
                        : `Enter ${week.total_missions} Doors`}
                    </Link>
                  )}
                </div>
              </article>
            );
          })}
        </section>
      )}

      <UploadSlidesModal open={uploadOpen} onClose={() => setUploadOpen(false)} />
    </div>
  );
}
