"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { regenerateWeek } from "@/lib/api";
import { usePeerQuest } from "@/lib/peerquest";

export default function WeekMissionsPage() {
  const params = useParams<{ weekId: string }>();
  const weekId = typeof params.weekId === "string" ? params.weekId : "week_6";
  const { learnerId, weeksData, loading, refreshAll } = usePeerQuest();
  const [regenBusy, setRegenBusy] = useState(false);

  const week = weeksData?.weeks.find((w) => w.week_id === weekId) ?? null;

  async function handleRegenerateHere() {
    if (!week) return;
    setRegenBusy(true);
    try {
      await regenerateWeek(week.week_id, { learner_id: learnerId });
      await refreshAll();
    } finally {
      setRegenBusy(false);
    }
  }

  if (loading && !week) {
    return (
      <div className="card">
        <p className="muted">Loading week missions...</p>
      </div>
    );
  }

  if (!week) {
    return (
      <div className="card stack">
        <h2>Wing not found</h2>
        <Link href="/" className="btn btn-navy" style={{ alignSelf: "flex-start" }}>
          Back to Escape Map
        </Link>
      </div>
    );
  }

  const monsterDistance = weeksData?.monster_distance ?? 55;
  const monsterName = weeksData?.monster_name ?? "The Glitch Hound";
  const escapedVault = Boolean(weeksData?.escaped_vault);
  const dangerChase = monsterDistance <= 35 && !escapedVault;

  if (week.locked) {
    return (
      <div className="stack" style={{ gap: 20 }}>
        <div>
          <Link href="/" className="muted" style={{ fontWeight: 700, fontSize: "0.9rem" }}>
            &larr; Back to Escape Map
          </Link>
        </div>
        <section className="card is-locked stack" style={{ gap: 12 }}>
          <div className="spread">
            <span className="badge badge-warn">{week.vault_wing ?? `Week ${week.week_number}`}</span>
            <span className="badge badge-warn">Locked</span>
          </div>
          <h1>{week.title}</h1>
          <p className="muted">
            {week.unlock_hint ?? "Complete the prior wing to unlock these vault doors."}
          </p>
          <div>
            <Link href="/" className="btn btn-green">
              Return to Unlocked Wing &rarr;
            </Link>
          </div>
        </section>
      </div>
    );
  }

  return (
    <div className="stack" style={{ gap: 20 }}>
      <section className="quest-hero">
        <div className="week-hero-split">
          <header className="page-head" style={{ alignItems: "flex-start" }}>
            <div>
              <Link href="/" className="muted" style={{ fontWeight: 700, fontSize: "0.9rem" }}>
                &larr; Escape Map
              </Link>
              <div className="row" style={{ gap: 8, marginTop: 8 }}>
                <span className="badge badge-green">
                  {week.vault_wing ?? `Week ${week.week_number}`}
                </span>
                <span className="badge">
                  {week.completed_count} / {week.total_missions} doors cleared
                </span>
                {week.pending_regeneration ? (
                  <span className="badge badge-danger" style={{ gap: 4 }}>
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M18 6 6 18" />
                      <path d="m6 6 12 12" />
                    </svg>
                    Regeneration Needed
                  </span>
                ) : null}
              </div>
              <h1 style={{ marginTop: 8 }}>{week.title}</h1>
              {week.story_quest ? (
                <p style={{ marginTop: 6, color: "#e9d5ff", fontWeight: 600 }}>
                  {week.story_quest}
                </p>
              ) : null}
              <p className="page-sub">{week.summary}</p>
            </div>
          </header>

          <div className="week-hero-media">
            <img
              src={week.story_image ?? "/story/week-6-heap-spire.png"}
              alt={week.story_image_alt ?? week.title}
              className="week-hero-img"
            />
          </div>
        </div>

        <div className="chase-hud">
          <div className="spread">
            <strong>{monsterName} Distance</strong>
            <span className={`badge ${escapedVault ? "badge-pass" : dangerChase ? "badge-danger" : "badge-green"}`}>
              {escapedVault
                ? "Escaped · 100m"
                : monsterDistance === 0
                  ? "0m · Caught!"
                  : `${monsterDistance}m / 100m lead`}
            </span>
          </div>
          <div className="chase-track">
            <div
              className={`chase-fill ${dangerChase ? "is-danger" : ""}`}
              style={{ width: `${Math.max(4, Math.min(100, monsterDistance))}%` }}
            />
          </div>
        </div>
      </section>

      {week.weakness_focus_note || (week.week_weaknesses?.length ?? 0) > 0 ? (
        <section className="card-soft" aria-label="Dreamer weakness log summary">
          <div className="spread">
            <div className="row" style={{ gap: 8 }}>
              {week.pending_regeneration ? (
                <span className="icon-badge-inline is-danger" aria-hidden="true">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M18 6 6 18" />
                    <path d="m6 6 12 12" />
                  </svg>
                </span>
              ) : null}
              <strong>
                {week.pending_regeneration
                  ? "Dreamer Flagged This Wing for Regeneration"
                  : week.adaptation_mode === "regenerate_week"
                    ? "Dreamer Regenerated Week (Weakness Focus)"
                    : week.adaptation_mode === "add_alex_drill"
                      ? "Dreamer Added Mission 4 Weakness Drill"
                      : "Dreamer Logged Weaknesses"}
              </strong>
            </div>
            {week.pending_regeneration ? (
              <span className="badge badge-danger" style={{ gap: 4 }}>
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M18 6 6 18" />
                  <path d="m6 6 12 12" />
                </svg>
                Round {(week.regeneration_count ?? 0) + 2} Ready
              </span>
            ) : week.adaptation_mode === "regenerate_week" ? (
              <span className="badge badge-danger">
                Round {(week.regeneration_count ?? 0) + 1}
              </span>
            ) : week.adaptation_mode === "add_alex_drill" ? (
              <span className="badge badge-warn">+1 Alex Drill</span>
            ) : null}
          </div>
          {week.weakness_focus_note ? (
            <p className="muted" style={{ fontSize: "0.9rem" }}>
              {week.weakness_focus_note}
            </p>
          ) : null}
          {(week.week_weaknesses?.length ?? 0) > 0 ? (
            <div className="row" style={{ gap: 8 }}>
              {week.week_weaknesses?.map((entry) => (
                <span
                  key={`${entry.mission_key}-${entry.weakness_code}`}
                  className={`badge ${entry.passed_mission ? "badge-warn" : "badge-danger"}`}
                  title={entry.last_detail}
                >
                  {entry.label}: {entry.count}x ({entry.passed_mission ? "passed" : "needs fix"})
                </span>
              ))}
            </div>
          ) : null}
          {week.pending_regeneration ? (
            <div>
              <button
                type="button"
                className="btn btn-green"
                disabled={regenBusy}
                onClick={() => void handleRegenerateHere()}
              >
                {regenBusy ? "Regenerating Week..." : "Regenerate Week Missions"}
              </button>
            </div>
          ) : null}
        </section>
      ) : null}

      <section className="missions-grid" aria-label="Week missions">
        {week.missions.map((mission) => {
          const isLocked = Boolean(mission.locked);
          return (
            <article
              key={mission.mission_key}
              className={`card card-fill ${isLocked ? "is-locked" : ""}`}
            >
              <div className="spread">
                <span className="badge">{mission.tool_label}</span>
                {isLocked ? (
                  <span className="badge badge-warn">Locked</span>
                ) : mission.mission_number === 3 && week.pending_regeneration ? (
                  <span className="badge badge-danger" style={{ gap: 4 }}>
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M18 6 6 18" />
                      <path d="m6 6 12 12" />
                    </svg>
                    Needs Regen
                  </span>
                ) : mission.auto_solved ? (
                  <span className="badge badge-warn">Solution Shown</span>
                ) : (
                  <span className={`badge ${mission.completed ? "badge-pass" : ""}`}>
                    {mission.completed ? "Cleared" : "Open"}
                  </span>
                )}
              </div>

              <div>
                {mission.quest_title ? (
                  <p className="muted" style={{ fontSize: "0.82rem", fontWeight: 700, marginBottom: 4 }}>
                    {mission.quest_title}
                  </p>
                ) : null}
                <h2>{mission.title}</h2>
                {mission.story_beat ? (
                  <p style={{ marginTop: 6, fontSize: "0.9rem", color: "#e9d5ff" }}>
                    {mission.story_beat}
                  </p>
                ) : null}
                <p className="muted" style={{ marginTop: 6 }}>
                  {mission.summary}
                </p>
              </div>

              <div className="card-footer-action">
                {isLocked ? (
                  <div className="stack" style={{ gap: 8 }}>
                    <button
                      type="button"
                      className="btn btn-outline btn-block"
                      disabled
                    >
                      Locked Door
                    </button>
                    {mission.unlock_hint ? (
                      <p className="muted" style={{ fontSize: "0.82rem", textAlign: "center" }}>
                        {mission.unlock_hint}
                      </p>
                    ) : null}
                  </div>
                ) : (
                  <Link
                    href={`/week/${week.week_id}/mission/${mission.mission_number}`}
                    className={`btn btn-block ${mission.completed ? "btn-outline" : "btn-green"}`}
                  >
                    {mission.completed
                      ? `Replay Door ${mission.mission_number}`
                      : `Open Door ${mission.mission_number}`}
                  </Link>
                )}
              </div>
            </article>
          );
        })}
      </section>
    </div>
  );
}
