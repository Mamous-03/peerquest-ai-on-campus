"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { RewardOverlay } from "@/components/RewardOverlay";
import {
  regenerateWeek,
  runDreamCycle,
  startSession,
  submitTeachMission,
  type DreamResponse,
  type SimpleWeek,
  type TeachMissionResponse,
} from "@/lib/api";
import { usePeerQuest } from "@/lib/peerquest";

function sampleExplanation(week: SimpleWeek): string {
  if (week.demo_teach_sample) {
    return week.demo_teach_sample;
  }
  if (week.algorithm === "min_heap_sift_down") {
    return "During siftDown, comparing arr[right] < arr[smallest] moves the minimum child to parent index i so the min-heap invariant holds.";
  }
  if (week.algorithm === "min_heap_sift_up") {
    return "Using while i > 0 lets nodes at child index 1 or 2 compare against root index 0 so the minimum reaches the root under the min-heap invariant.";
  }
  if (week.algorithm === "min_heap_leaf_bound") {
    return "Breaking only on left >= n lets a valid single left child at index n - 1 swap cleanly under the min-heap invariant.";
  }
  if (week.algorithm === "hash_linear_probing") {
    return "Deleted tombstone -2 may sit before collided keys in the probe chain, so find(k) must skip -2 and stop only at empty slot -1.";
  }
  if (week.algorithm === "hash_linear_probing_wrap") {
    return "A collision probe reaching slot m - 1 must wrap circularly with (idx + 1) % m to slot 0 instead of missing keys.";
  }
  if (week.algorithm === "hash_linear_probing_steps") {
    return "Linear probing must check all m slots with range(m) so keys after tombstones or collisions on the final slot are not missed.";
  }
  if (week.algorithm === "insertion_sort") {
    return "When j >= 0 we compare index 0 so the smallest key shifts to arr[0] before j = -1 stops.";
  }
  if (week.algorithm === "binary_search_first_occurrence") {
    return "Saving ans = mid and setting right = mid - 1 keeps our match while checking left for earlier duplicates.";
  }
  if (week.algorithm === "bst_locate") {
    return "By k1 <= k < k2 left invariant, exact splitter keys stay in the left subtree so locate hits the minimal leaf.";
  }
  if (week.algorithm === "bst_locate_leaf") {
    return "External BST locate returns the smallest stored leaf >= target, so arr[left] >= target includes exact matches instead of returning -1.";
  }
  if (week.algorithm === "bst_locate_split") {
    return "When arr[mid] >= target, mid itself may be the smallest candidate answer, so setting right = mid keeps it in range instead of skipping it.";
  }
  return "When left == right one single element remains to check, and mid + 1 or mid - 1 shrinks bounds so it stops cleanly.";
}

export function DreamerMission({ week }: { week: SimpleWeek }) {
  const router = useRouter();
  const { learnerId, weeksData, refreshAll } = usePeerQuest();
  const puzzle = week.teach_puzzle;

  const firstOptionId = puzzle.options[0]?.option_id ?? "";
  const [selectedOptionId, setSelectedOptionId] = useState<string>(firstOptionId);
  const [explanation, setExplanation] = useState<string>("");
  const [teachBusy, setTeachBusy] = useState(false);
  const [teachResult, setTeachResult] = useState<TeachMissionResponse | null>(null);

  const [dreamBusy, setDreamBusy] = useState(false);
  const [regenBusy, setRegenBusy] = useState(false);
  const [dreamResult, setDreamResult] = useState<DreamResponse | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [rewardState, setRewardState] = useState<{
    open: boolean;
    variant: "mission" | "week";
    title: string;
    subtitle: string;
    badgeText: string;
    monsterDistance?: number;
    ctaLabel: string;
    ctaHref?: string;
  } | null>(null);

  useEffect(() => {
    setSelectedOptionId(firstOptionId);
    setExplanation("");
    setTeachResult(null);
    setDreamResult(null);
    setErrMsg(null);
    setRewardState(null);
  }, [week.week_id, learnerId]);

  useEffect(() => {
    setSelectedOptionId((prev) =>
      puzzle.options.some((opt) => opt.option_id === prev) ? prev : firstOptionId,
    );
  }, [firstOptionId, puzzle.options]);

  async function handleTeachSubmit(event: FormEvent) {
    event.preventDefault();
    if (explanation.trim().length < 5) {
      setErrMsg("Write one short sentence explaining why your rule works.");
      return;
    }
    setTeachBusy(true);
    setErrMsg(null);
    try {
      const res = await submitTeachMission({
        learner_id: learnerId,
        mission_id: puzzle.mission_id,
        chapter_id: week.chapter_id,
        week_id: week.week_id,
        selected_option_id: selectedOptionId,
        student_explanation: explanation.trim(),
        demo_mode: false,
      });
      setTeachResult(res);
      if (res.passed) {
        setRewardState({
          open: true,
          variant: "mission",
          title: "Door 3 Rule Mastered!",
          subtitle:
            "Alex understood your invariant explanation. Run Dreamer Study Plan to lock in your escape route.",
          badgeText: "Door 3 Cleared · +12m",
          monsterDistance: res.monster_distance,
          ctaLabel: "Continue to Dreamer Plan",
        });
      }
      await refreshAll();
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Could not grade explanation.");
    } finally {
      setTeachBusy(false);
    }
  }

  async function handleRunDreamer() {
    setDreamBusy(true);
    setErrMsg(null);
    try {
      let sid: string | null = null;
      try {
        sid =
          sessionStorage.getItem(`pq-sess-${learnerId}-${week.week_id}-${week.chapter_id}`) ??
          sessionStorage.getItem(`pq-sess-${learnerId}-${week.week_id}`);
      } catch {
        sid = null;
      }
      if (!sid) {
        const started = await startSession({
          learner_id: learnerId,
          chapter_id: week.chapter_id,
          week_id: week.week_id,
        });
        sid = started.session.session_id;
      }
      const res = await runDreamCycle({ session_id: sid, demo_mode: false });
      setDreamResult(res);
      if (res.adaptation?.action === "none" && res.blueprint.outcome_branch === "path_a_mastery") {
        const escaped = week.week_id === "week_8";
        const unlockedNext = res.unlocked_next_week_id;
        setRewardState({
          open: true,
          variant: "week",
          title: escaped ? "Glitch Vault Escaped!" : "Vault Wing Cleared!",
          subtitle: escaped
            ? "You sealed all 3 Vault Wings and outran the Glitch Hound to 100m!"
            : unlockedNext
              ? `You cleared ${week.title} and unlocked the next Vault Wing.`
              : `You cleared ${week.title} cleanly and pushed the Glitch Hound back!`,
          badgeText: escaped ? "Vault Escaped · 100m" : "Wing Complete · +15m",
          monsterDistance: res.monster_distance,
          ctaLabel: unlockedNext ? "Enter Next Vault Wing ->" : "Back to Escape Map ->",
          ctaHref: unlockedNext ? `/week/${unlockedNext}` : "/",
        });
      }
      await refreshAll();
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Dreamer consolidation failed.");
    } finally {
      setDreamBusy(false);
    }
  }

  async function handleRegenerateWeek() {
    setRegenBusy(true);
    setErrMsg(null);
    try {
      await regenerateWeek(week.week_id, { learner_id: learnerId });
      try {
        sessionStorage.removeItem(`pq-sess-${learnerId}-${week.week_id}-${week.chapter_id}`);
        sessionStorage.removeItem(`pq-sess-${learnerId}-${week.week_id}`);
      } catch {
        // Ignore storage unavailability.
      }
      await refreshAll();
      router.push(`/week/${week.week_id}`);
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Could not regenerate week.");
    } finally {
      setRegenBusy(false);
    }
  }

  const unlockedCid = dreamResult?.blueprint.unlocked_chapter_id;
  const nextWeekId =
    unlockedCid === "chapter_week6_min_heap" ||
    unlockedCid === "chapter_week6_drill_sift_up" ||
    unlockedCid === "chapter_week6_drill_leaf_bound"
      ? "week_6"
      : unlockedCid === "chapter_bst_locate" ||
          unlockedCid === "chapter_week7_drill_leaf" ||
          unlockedCid === "chapter_week7_drill_split"
        ? "week_7"
        : unlockedCid === "chapter_week8_linear_probing" ||
            unlockedCid === "chapter_week8_drill_wrap" ||
            unlockedCid === "chapter_week8_drill_steps"
          ? "week_8"
          : (weeksData?.recommended_week_id ?? "week_6");

  const displayedWeaknesses = dreamResult?.weakness_logs ?? week.week_weaknesses ?? [];
  const adaptationAction = dreamResult?.adaptation?.action;
  const teachCompleted = Boolean(teachResult?.passed || week.missions[2]?.completed);

  return (
    <>
      <div className="workspace-grid">
      {/* Left: Teach Alex */}
      <section className="card">
        <div className="spread">
          <h2>1. Explain the Rule to Alex</h2>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            onClick={() => {
              const preferredId = week.demo_teach_option_id;
              const validOpt =
                (preferredId && puzzle.options.find((o) => o.option_id === preferredId)) ||
                puzzle.options.find(
                  (o) =>
                    o.option_id === "opt_pick_smallest" ||
                    o.option_id === "opt_sift_up_root" ||
                    o.option_id === "opt_left_ge_n" ||
                    o.option_id === "opt_ge_left" ||
                    o.option_id === "opt_leaf_ge" ||
                    o.option_id === "opt_keep_mid" ||
                    o.option_id === "opt_skip_tombstone" ||
                    o.option_id === "opt_wrap_mod_m" ||
                    o.option_id === "opt_range_m" ||
                    o.option_id === "opt_le_check" ||
                    o.option_id === "opt_ge0_shift" ||
                    o.option_id === "opt_keep_left" ||
                    o.option_id === "c_opt_valid",
                ) ||
                puzzle.options[1] ||
                puzzle.options[0];
              if (validOpt) setSelectedOptionId(validOpt.option_id);
              setExplanation(sampleExplanation(week));
            }}
          >
            Fill sample answer
          </button>
        </div>

        <div className="card-soft">
          <strong>{puzzle.concept_title}</strong>
          <p>{puzzle.alex_question}</p>
        </div>

        <form className="stack" onSubmit={handleTeachSubmit}>
          <div className="stack" style={{ gap: 8 }}>
            {puzzle.options.map((opt) => (
              <button
                key={opt.option_id}
                type="button"
                className={`option-btn ${selectedOptionId === opt.option_id ? "is-selected" : ""}`}
                onClick={() => setSelectedOptionId(opt.option_id)}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <label className="stack" style={{ gap: 6 }}>
            <strong>{puzzle.explanation_prompt}</strong>
            <textarea
              rows={3}
              value={explanation}
              onChange={(e) => setExplanation(e.target.value)}
              placeholder="Explain why this rule works in one or two short sentences..."
            />
          </label>

          {errMsg ? <div className="alert alert-danger">{errMsg}</div> : null}

          <button type="submit" className="btn btn-navy" disabled={teachBusy}>
            {teachBusy ? "Alex is reading..." : "Check Explanation with Alex"}
          </button>
        </form>

        {teachResult ? (
          <div className={`alert ${teachResult.passed ? "alert-pass" : "alert-warn"}`}>
            <strong>Alex:</strong> {teachResult.peer_response.message}
          </div>
        ) : null}
      </section>

      {/* Right: Dreamer Memory & Next Schedule */}
      <section className="card">
        <h2>2. Dreamer Memory &amp; Next Plan</h2>
        <p className="muted">
          Dreamer removes stale study notes, keeps real mistakes, and schedules your next focus week.
        </p>

        <button
          type="button"
          className="btn btn-green"
          disabled={dreamBusy || !teachCompleted}
          onClick={() => void handleRunDreamer()}
        >
          {dreamBusy ? "Running Dreamer..." : "Run Dreamer Study Plan"}
        </button>
        {!teachCompleted ? (
          <p className="muted" style={{ fontSize: "0.86rem" }}>
            Pass Step 1 (Explain the Rule to Alex) first to run Dreamer and unlock the next Vault Wing.
          </p>
        ) : null}

        {dreamResult ? (
          <div className="stack">
            <div
              className={`alert ${
                adaptationAction === "regenerate_week"
                  ? "alert-danger"
                  : adaptationAction === "add_alex_drill"
                    ? "alert-warn"
                    : "alert-pass"
              }`}
            >
              <strong>
                {adaptationAction === "regenerate_week"
                  ? `Regeneration Ready (Round ${(dreamResult.adaptation?.regenerated_round ?? 0) + 1}):`
                  : adaptationAction === "add_alex_drill"
                    ? "Added Mission 4 Alex Weakness Drill:"
                    : "Next Focus:"}
              </strong>{" "}
              {dreamResult.blueprint.next_chapter_title}
              <p style={{ marginTop: 4 }}>{dreamResult.blueprint.rationale}</p>
            </div>

            {displayedWeaknesses.length > 0 ? (
              <div className="card-soft">
                <strong>Logged Weaknesses &amp; Mistake Counts</strong>
                <div className="stack" style={{ gap: 6 }}>
                  {displayedWeaknesses.map((entry) => (
                    <div
                      key={`${entry.week_id}-${entry.mission_key}-${entry.weakness_code}`}
                      className="spread"
                      style={{ fontSize: "0.86rem" }}
                    >
                      <span>
                        {entry.label}{" "}
                        <span className="muted">({entry.mission_key.toUpperCase()})</span>
                      </span>
                      <div className="row" style={{ gap: 6 }}>
                        <span className="badge badge-warn">{entry.count}x</span>
                        <span
                          className={`badge ${entry.passed_mission ? "badge-pass" : "badge-danger"}`}
                        >
                          {entry.passed_mission ? "Passed" : "Active"}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}

            <div className="card-soft">
              <strong>Memory Cleanup</strong>
              <p className="muted">
                Removed {dreamResult.pruned_log_count} stale logs and kept{" "}
                {dreamResult.retained_log_count} verified signals.
              </p>
              {dreamResult.blueprint.pruned_logs.slice(0, 2).map((item) => (
                <div key={item.log_id} style={{ fontSize: "0.84rem" }}>
                  <span style={{ textDecoration: "line-through", color: "var(--muted)" }}>
                    {item.original_text}
                  </span>
                </div>
              ))}
            </div>

            <div className="row">
              {adaptationAction === "add_alex_drill" ? (
                <Link href={`/week/${week.week_id}/mission/4`} className="btn btn-green">
                  Start Mission 4: Catch Alex&apos;s Weakness Bug &rarr;
                </Link>
              ) : adaptationAction === "regenerate_week" ? (
                <button
                  type="button"
                  className="btn btn-green"
                  disabled={regenBusy}
                  onClick={() => void handleRegenerateWeek()}
                >
                  {regenBusy
                    ? "Regenerating Week..."
                    : `Regenerate Week Missions (Round ${(dreamResult.adaptation?.regenerated_round ?? 0) + 1}) ->`}
                </button>
              ) : (
                <Link
                  href={`/week/${dreamResult.unlocked_next_week_id ?? nextWeekId}`}
                  className="btn btn-navy"
                >
                  {dreamResult.unlocked_next_week_id
                    ? "Enter Next Vault Wing ->"
                    : "Open Recommended Wing ->"}
                </Link>
              )}
              <Link href="/progress" className="btn btn-outline">
                View Full Progress
              </Link>
            </div>
          </div>
        ) : (
          <div className="stack">
            {displayedWeaknesses.length > 0 ? (
              <div className="card-soft">
                <strong>Weaknesses Tracked This Week</strong>
                <div className="row" style={{ gap: 6 }}>
                  {displayedWeaknesses.map((entry) => (
                    <span
                      key={`${entry.mission_key}-${entry.weakness_code}`}
                      className="badge badge-warn"
                    >
                      {entry.label}: {entry.count}x
                    </span>
                  ))}
                </div>
              </div>
            ) : null}
            <div className="card-dashed">
              <strong>How Dreamer Works</strong>
              <span className="muted" style={{ fontSize: "0.88rem" }}>
                1. Orient on learner history &rarr; 2. Gather signals &rarr; 3. Remove stale notes &rarr; 4. Schedule next practice.
              </span>
            </div>
          </div>
        )}
      </section>
      </div>
      {rewardState ? (
        <RewardOverlay
          open={rewardState.open}
          variant={rewardState.variant}
          title={rewardState.title}
          subtitle={rewardState.subtitle}
          badgeText={rewardState.badgeText}
          monsterDistance={rewardState.monsterDistance}
          ctaLabel={rewardState.ctaLabel}
          ctaHref={rewardState.ctaHref}
          onClose={() => setRewardState(null)}
        />
      ) : null}
    </>
  );
}
