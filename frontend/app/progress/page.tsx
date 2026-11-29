"use client";

import { useState, type FormEvent } from "react";
import { FormattedSolution } from "@/components/RewardOverlay";
import {
  deleteNote,
  searchNotesApi,
  uploadNote,
  type NoteSearchMatch,
} from "@/lib/api";
import { usePeerQuest } from "@/lib/peerquest";

function formatDoorLabel(missionKey: string): string {
  if (missionKey === "m1") return "Door 1";
  if (missionKey === "m2") return "Door 2";
  if (missionKey === "m3") return "Door 3";
  if (missionKey === "m4_drill") return "Door 4";
  return missionKey.toUpperCase();
}

function formatWeekLabel(weekId: string, weeks: { week_id: string; week_number: number }[] | undefined): string {
  const matched = weeks?.find((w) => w.week_id === weekId);
  if (matched) return `Week ${matched.week_number}`;
  const m = weekId.match(/^week_(\d+)$/);
  if (m) return `Week ${m[1]}`;
  return "Custom Week";
}

export default function ProgressPage() {
  const { learnerId, weeksData, progress, notes, refreshAll } = usePeerQuest();

  const [title, setTitle] = useState("");
  const [topic, setTopic] = useState("");
  const [content, setContent] = useState("");
  const [saving, setSaving] = useState(false);
  const [noteErr, setNoteErr] = useState<string | null>(null);

  const [query, setQuery] = useState("");
  const [searchResults, setSearchResults] = useState<NoteSearchMatch[] | null>(null);
  const [expandedNoteIds, setExpandedNoteIds] = useState<Record<string, boolean>>({});

  async function handleSaveNote(event: FormEvent) {
    event.preventDefault();
    setNoteErr(null);
    if (title.trim().length < 2 || content.trim().length < 5) {
      setNoteErr("Enter a title (at least 2 chars) and note text (at least 5 chars).");
      return;
    }
    setSaving(true);
    try {
      await uploadNote({
        learner_id: learnerId,
        title: title.trim(),
        topic: topic.trim() || null,
        content: content.trim(),
      });
      setTitle("");
      setContent("");
      setSearchResults(null);
      await refreshAll();
    } catch (err) {
      setNoteErr(err instanceof Error ? err.message : "Could not save note.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(noteId: string) {
    try {
      await deleteNote(learnerId, noteId);
      setSearchResults(null);
      await refreshAll();
    } catch (err) {
      setNoteErr(err instanceof Error ? err.message : "Could not delete note.");
    }
  }

  async function handleSearch(event: FormEvent) {
    event.preventDefault();
    if (!query.trim()) {
      setSearchResults(null);
      return;
    }
    try {
      const res = await searchNotesApi(learnerId, query.trim());
      setSearchResults(res.matches);
    } catch (err) {
      setNoteErr(err instanceof Error ? err.message : "Search failed.");
    }
  }

  const masteryEntries = Object.entries(progress?.current_mastery ?? {});

  return (
    <div className="stack" style={{ gap: 20 }}>
      <header className="page-head">
        <div>
          <h1>Progress &amp; Lecture Notes</h1>
          <p className="page-sub">
            Track skill mastery for <strong>{progress?.learner.display_name ?? learnerId}</strong> and manage your study notes.
          </p>
        </div>
        <span className="badge badge-pass">
          Storage: {progress?.storage_mode ?? "memory"} | Notes: {notes?.storage_backend ?? "memory"}
        </span>
      </header>

      <div className="two-col">
        {/* Skill Mastery */}
        <section className="card">
          <h2>Skill Mastery</h2>
          {masteryEntries.map(([skill, val]) => {
            const delta = progress?.mastery_delta?.[skill] ?? 0;
            const deltaLabel = delta > 0 ? `+${delta}` : delta < 0 ? `${delta}` : "0";
            return (
              <div key={skill} className="stack" style={{ gap: 4 }}>
                <div className="spread">
                  <span style={{ fontWeight: 650 }}>{skill}</span>
                  <div className="row" style={{ gap: 6 }}>
                    <span
                      className={`badge ${delta > 0 ? "badge-pass" : delta < 0 ? "badge-danger" : ""}`}
                    >
                      {deltaLabel}
                    </span>
                    <strong>{val}%</strong>
                  </div>
                </div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${val}%` }} />
                </div>
              </div>
            );
          })}

          <div className="card-soft">
            <strong>Active Blind Spots</strong>
            {progress?.active_blind_spots.length ? (
              <div className="row">
                {progress.active_blind_spots.map((spot) => (
                  <span key={spot} className="badge badge-danger">
                    {spot}
                  </span>
                ))}
              </div>
            ) : (
              <span className="muted">No active blind spots logged.</span>
            )}
          </div>
        </section>

        {/* Dreamer History */}
        <section className="card">
          <h2>Dreamer Consolidation Log ({progress?.recent_dreams.length ?? 0})</h2>
          {progress?.recent_dreams.length ? (
            progress.recent_dreams.map((item) => (
              <div key={item.dream_id} className="card-soft">
                <div className="spread">
                  <strong>{item.blueprint.next_chapter_title}</strong>
                  <span className="badge badge-green">
                    {item.blueprint.outcome_branch === "path_a_mastery" ? "Mastery" : "Review Drill"}
                  </span>
                </div>
                <div className="muted" style={{ fontSize: "0.88rem" }}>
                  <FormattedSolution text={item.blueprint.rationale} />
                </div>
              </div>
            ))
          ) : (
            <p className="muted">
              Complete Door 3 on any week to record a Dreamer study plan here.
            </p>
          )}
        </section>
      </div>

      {/* Logged Weaknesses & Mistake Counts */}
      <section className="card">
        <div className="spread">
          <h2>Logged Weaknesses &amp; Mistake Counts ({progress?.weakness_logs?.length ?? 0})</h2>
          <span className="badge badge-warn">Kept even after passing</span>
        </div>
        {progress?.weakness_logs?.length ? (
          <div className="stack" style={{ gap: 10 }}>
            {progress.weakness_logs.map((entry) => (
              <div
                key={`${entry.week_id}-${entry.mission_key}-${entry.weakness_code}`}
                className="card-soft"
              >
                <div className="spread">
                  <strong>{entry.label}</strong>
                  <div className="row" style={{ gap: 6 }}>
                    <span className="badge">
                      {formatWeekLabel(entry.week_id, weeksData?.weeks)} · {formatDoorLabel(entry.mission_key)}
                    </span>
                    <span className="badge badge-warn">{entry.count}x</span>
                    <span
                      className={`badge ${entry.passed_mission ? "badge-pass" : "badge-danger"}`}
                    >
                      {entry.passed_mission ? "Passed" : "Active"}
                    </span>
                  </div>
                </div>
                <div className="muted" style={{ fontSize: "0.86rem" }}>
                  <FormattedSolution text={entry.last_detail} />
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="muted">
            No weakness mistakes logged yet. Any mistake made before or after passing appears here.
          </p>
        )}
      </section>

      {/* S3 Notes */}
      <section className="card">
        <div className="spread">
          <h2>Study Notes ({notes?.total_notes ?? 0})</h2>
          <form className="row" onSubmit={handleSearch}>
            <input
              type="text"
              style={{ width: 220 }}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search notes..."
            />
            <button type="submit" className="btn btn-outline btn-sm">
              Search
            </button>
            {searchResults ? (
              <button
                type="button"
                className="btn btn-outline btn-sm"
                onClick={() => {
                  setQuery("");
                  setSearchResults(null);
                }}
              >
                Clear
              </button>
            ) : null}
          </form>
        </div>

        <div className="two-col">
          <form className="stack" onSubmit={handleSaveNote}>
            <label className="stack" style={{ gap: 4 }}>
              <strong>Note Title</strong>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Binary Search Loop Rule"
              />
            </label>
            <label className="stack" style={{ gap: 4 }}>
              <strong>Topic</strong>
              <input
                type="text"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="e.g. Binary Heaps or Hashing"
              />
            </label>
            <label className="stack" style={{ gap: 4 }}>
              <strong>Note Content</strong>
              <textarea
                rows={3}
                value={content}
                onChange={(e) => setContent(e.target.value)}
                placeholder="Write a short rule or exam note..."
              />
            </label>
            {noteErr ? <div className="alert alert-danger">{noteErr}</div> : null}
            <button type="submit" className="btn btn-green" disabled={saving}>
              {saving ? "Saving..." : "Save Note"}
            </button>
          </form>

          <div className="stack">
            {searchResults ? (
              <>
                <strong>Search Matches ({searchResults.length})</strong>
                {searchResults.length === 0 ? (
                  <p className="muted">No matching notes found.</p>
                ) : (
                  searchResults.map((match) => (
                    <div key={match.note_id} className="card-soft">
                      <strong>{match.title}</strong>
                      <p className="muted" style={{ fontSize: "0.88rem" }}>
                        {match.snippet}
                      </p>
                    </div>
                  ))
                )}
              </>
            ) : notes?.notes.length ? (
              notes.notes.map((note) => {
                const isLong = note.content.length > 200;
                const isExpanded = Boolean(expandedNoteIds[note.note_id]);
                const shortText = isLong
                  ? `${note.content.slice(0, 200).trim()}...`
                  : note.content;
                return (
                  <div key={note.note_id} className="card-soft">
                    <div className="note-card-head">
                      <div className="stack" style={{ gap: 4, minWidth: 0 }}>
                        <strong className="note-title">{note.title}</strong>
                        {note.topic ? (
                          <span className="badge" style={{ alignSelf: "flex-start" }}>
                            {note.topic}
                          </span>
                        ) : null}
                      </div>
                      <div className="row" style={{ gap: 6, flexShrink: 0 }}>
                        {isLong ? (
                          <button
                            type="button"
                            className="btn btn-outline btn-sm"
                            onClick={() =>
                              setExpandedNoteIds((prev) => ({
                                ...prev,
                                [note.note_id]: !prev[note.note_id],
                              }))
                            }
                          >
                            {isExpanded ? "Show less" : "Show more"}
                          </button>
                        ) : null}
                        <button
                          type="button"
                          className="btn btn-danger-outline btn-sm"
                          onClick={() => void handleDelete(note.note_id)}
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                    {isExpanded ? (
                      <div className="note-expanded">{note.content}</div>
                    ) : (
                      <p className="note-preview">{shortText}</p>
                    )}
                  </div>
                );
              })
            ) : (
              <p className="muted">No saved notes yet. Add a note on the left or upload slides on Home.</p>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
