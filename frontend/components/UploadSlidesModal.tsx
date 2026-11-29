"use client";

import { useEffect, useState, type FormEvent } from "react";
import { usePeerQuest } from "@/lib/peerquest";

export function UploadSlidesModal({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { learnerId, weeksData, backendOnline, uploadLectureFiles } = usePeerQuest();
  const [slidesFile, setSlidesFile] = useState<File | null>(null);
  const [exerciseFile, setExerciseFile] = useState<File | null>(null);
  const nextWeekNumber =
    (weeksData?.weeks ?? []).reduce((maxNum, wk) => Math.max(maxNum, wk.week_number), 8) + 1;
  const [weekLabel, setWeekLabel] = useState(`Week ${nextWeekNumber}`);
  const [topicTitle, setTopicTitle] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setWeekLabel(`Week ${nextWeekNumber}`);
    setTopicTitle("");
    setUploadError(null);
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose, nextWeekNumber]);

  if (!open) return null;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!slidesFile) {
      setUploadError("Pick a .pdf, .txt, or .md slide file first.");
      return;
    }
    setUploading(true);
    setUploadError(null);
    try {
      const formData = new FormData();
      formData.append("slides_file", slidesFile);
      if (exerciseFile) {
        formData.append("exercise_file", exerciseFile);
      }
      formData.append("learner_id", learnerId);
      formData.append("week_label", weekLabel.trim() || `Week ${nextWeekNumber}`);
      formData.append("theme", topicTitle.trim());
      formData.append("demo_mode", "false");

      await uploadLectureFiles(formData);
      setSlidesFile(null);
      setExerciseFile(null);
      onClose();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="upload-modal-title"
      onClick={onClose}
    >
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="spread">
          <div>
            <h2 id="upload-modal-title">Add Study Week from Slides</h2>
            <p className="muted">
              Upload course slides (.pdf, .txt, or .md) to add a full 3-door Vault Wing week.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            aria-label="Close modal"
            onClick={onClose}
          >
            Close
          </button>
        </div>

        <form className="stack" onSubmit={handleSubmit}>
          <label className="stack" style={{ gap: 6 }}>
            <strong>1. Lecture Slides (.pdf, .txt, .md)</strong>
            <input
              type="file"
              accept=".pdf,.txt,.md"
              onChange={(e) => setSlidesFile(e.target.files?.[0] ?? null)}
            />
          </label>

          <label className="stack" style={{ gap: 6 }}>
            <strong>2. Exercise Sheet (optional)</strong>
            <input
              type="file"
              accept=".pdf,.txt,.md"
              onChange={(e) => setExerciseFile(e.target.files?.[0] ?? null)}
            />
          </label>

          <div className="two-col">
            <label className="stack" style={{ gap: 6 }}>
              <strong>Week Name</strong>
              <input
                type="text"
                value={weekLabel}
                onChange={(e) => setWeekLabel(e.target.value)}
                placeholder={`Week ${nextWeekNumber}`}
              />
              <span className="muted" style={{ fontSize: "0.8rem" }}>
                Use any week number, e.g. Week 5 or Week 9.
              </span>
            </label>
            <label className="stack" style={{ gap: 6 }}>
              <strong>Topic Title (optional)</strong>
              <input
                type="text"
                value={topicTitle}
                onChange={(e) => setTopicTitle(e.target.value)}
                placeholder="Auto-detected from slides"
              />
            </label>
          </div>

          {uploadError ? <div className="alert alert-danger">{uploadError}</div> : null}

          <div className="row" style={{ justifyContent: "flex-end" }}>
            <button type="button" className="btn btn-outline" onClick={onClose}>
              Cancel
            </button>
            <button
              type="submit"
              className="btn btn-green"
              disabled={uploading || !backendOnline}
            >
              {uploading ? "Adding Week..." : "Add Week to Quest"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
