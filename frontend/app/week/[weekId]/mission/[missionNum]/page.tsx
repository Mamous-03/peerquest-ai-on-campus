"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { BugHuntMission } from "@/components/BugHuntMission";
import { DreamerMission } from "@/components/DreamerMission";
import { WarmupMission } from "@/components/WarmupMission";
import { usePeerQuest } from "@/lib/peerquest";

export default function MissionPage() {
  const params = useParams<{ weekId: string; missionNum: string }>();
  const weekId = typeof params.weekId === "string" ? params.weekId : "week_6";
  const missionNum = Number(params.missionNum || "1");
  const { weeksData, loading } = usePeerQuest();

  const week = weeksData?.weeks.find((w) => w.week_id === weekId) ?? null;

  if (loading && !week) {
    return (
      <div className="card">
        <p className="muted">Loading mission...</p>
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

  if (week.locked) {
    return (
      <div className="card is-locked stack" style={{ gap: 12 }}>
        <div className="spread">
          <span className="badge badge-warn">{week.vault_wing ?? `Week ${week.week_number}`}</span>
          <span className="badge badge-warn">Locked</span>
        </div>
        <h2>Vault Wing Locked</h2>
        <p className="muted">
          {week.unlock_hint ?? "Complete the prior wing to unlock this mission."}
        </p>
        <div>
          <Link href="/" className="btn btn-green">
            Return to Escape Map &rarr;
          </Link>
        </div>
      </div>
    );
  }

  const safeNum =
    missionNum === 4 && week.missions.length >= 4
      ? 4
      : missionNum === 2 || missionNum === 3
        ? missionNum
        : 1;
  const activeMission = week.missions[safeNum - 1] ?? null;
  const firstOpenMission = week.missions.find((m) => !m.locked && !m.completed) ?? week.missions[0];

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div className="spread">
        <div>
          <Link
            href={`/week/${week.week_id}`}
            className="muted"
            style={{ fontWeight: 700, fontSize: "0.9rem" }}
          >
            &larr; {week.title}
          </Link>
          <h1 style={{ marginTop: 4 }}>
            {activeMission?.quest_title
              ? `${activeMission.quest_title} · ${activeMission.title}`
              : activeMission?.title ?? `Door ${safeNum}`}
          </h1>
          {activeMission?.story_beat ? (
            <p className="muted" style={{ marginTop: 4, fontSize: "0.92rem" }}>
              {activeMission.story_beat}
            </p>
          ) : null}
        </div>

        <nav className="mission-tabs" aria-label="Week missions">
          {week.missions.map((m) => {
            const marker =
              m.mission_number === 3 && week.pending_regeneration
                ? " ✕"
                : m.auto_solved
                  ? " ↺"
                  : m.completed
                    ? " ✓"
                    : "";
            const tabText = `${m.mission_number}. ${
              m.mission_number === 1
                ? "Warmup"
                : m.mission_number === 2
                  ? "Catch Bug"
                  : m.mission_number === 3
                    ? "Teach & Plan"
                    : "Weakness Drill"
            }${marker}`;

            if (m.locked) {
              return (
                <span
                  key={m.mission_key}
                  className={`mission-tab is-locked ${m.mission_number === safeNum ? "is-active" : ""}`}
                  title={m.unlock_hint ?? "Complete the prior door to unlock."}
                >
                  🔒 {tabText}
                </span>
              );
            }

            const needsRegenTab = m.mission_number === 3 && week.pending_regeneration;
            return (
              <Link
                key={m.mission_key}
                href={`/week/${week.week_id}/mission/${m.mission_number}`}
                className={`mission-tab ${m.mission_number === safeNum ? "is-active" : ""} ${
                  needsRegenTab ? "is-regen" : ""
                }`}
              >
                {tabText}
              </Link>
            );
          })}
        </nav>
      </div>

      {activeMission?.locked ? (
        <div className="card is-locked stack" style={{ gap: 12 }}>
          <div className="spread">
            <span className="badge badge-warn">{activeMission.tool_label}</span>
            <span className="badge badge-warn">Locked Door</span>
          </div>
          <h2>Door {safeNum} is Sealed</h2>
          <p className="muted">
            {activeMission.unlock_hint ?? "Pass the previous door first to unlock this challenge."}
          </p>
          <div className="row">
            {firstOpenMission && !firstOpenMission.locked ? (
              <Link
                href={`/week/${week.week_id}/mission/${firstOpenMission.mission_number}`}
                className="btn btn-green"
              >
                Go to Door {firstOpenMission.mission_number} &rarr;
              </Link>
            ) : null}
            <Link href={`/week/${week.week_id}`} className="btn btn-outline">
              Back to Wing Doors
            </Link>
          </div>
        </div>
      ) : (
        <>
          {safeNum === 1 ? <WarmupMission week={week} /> : null}
          {safeNum === 2 ? <BugHuntMission week={week} /> : null}
          {safeNum === 3 ? <DreamerMission week={week} /> : null}
          {safeNum === 4 && week.missions[3] ? (
            <BugHuntMission week={week} missionOverride={week.missions[3]} />
          ) : null}
        </>
      )}
    </div>
  );
}
