"use client";

import Link from "next/link";
import type { ReactNode } from "react";

const CONFETTI_PIECES = [
  { left: "8%", delay: "0ms", color: "#c084fc" },
  { left: "15%", delay: "90ms", color: "#34d399" },
  { left: "22%", delay: "40ms", color: "#7c5cff" },
  { left: "30%", delay: "140ms", color: "#ffb020" },
  { left: "38%", delay: "60ms", color: "#e9d5ff" },
  { left: "46%", delay: "120ms", color: "#34d399" },
  { left: "54%", delay: "30ms", color: "#c084fc" },
  { left: "62%", delay: "110ms", color: "#ffb020" },
  { left: "70%", delay: "70ms", color: "#7c5cff" },
  { left: "78%", delay: "150ms", color: "#34d399" },
  { left: "86%", delay: "50ms", color: "#e9d5ff" },
  { left: "92%", delay: "100ms", color: "#c084fc" },
];

export type OverlayVariant = "mission" | "week" | "regenerate" | "auto_advance";

function renderInlineCode(text: string): ReactNode[] {
  const parts = text.split(/(`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("`") && part.endsWith("`") && part.length >= 2) {
      return (
        <code key={idx} className="inline-code-pill">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

export function FormattedSolution({ text }: { text: string }) {
  const lines = text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

  if (lines.length <= 1) {
    return <span>{renderInlineCode(text)}</span>;
  }

  return (
    <div className="solution-lines">
      {lines.map((line, idx) => {
        const prefixMatch = line.match(
          /^(Correct rule|Bug on Line \d+|Fix|Why it works|Why|Failing test|Tip):\s*(.*)$/i,
        );
        if (prefixMatch) {
          return (
            <div key={idx} className="solution-line">
              <span className="solution-line-label">{prefixMatch[1]}:</span>{" "}
              <span>{renderInlineCode(prefixMatch[2])}</span>
            </div>
          );
        }
        return (
          <div key={idx} className="solution-line">
            {renderInlineCode(line)}
          </div>
        );
      })}
    </div>
  );
}

function BurstIcon({ variant }: { variant: OverlayVariant }) {
  if (variant === "regenerate") {
    return (
      <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M18 6 6 18" />
        <path d="m6 6 12 12" />
      </svg>
    );
  }
  if (variant === "auto_advance") {
    return (
      <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
        <path d="M5 12h14" />
        <path d="m12 5 7 7-7 7" />
      </svg>
    );
  }
  if (variant === "week") {
    return (
      <svg width="34" height="34" viewBox="0 0 24 24" fill="currentColor">
        <path d="M12 2.5 14.9 8.4l6.5.9-4.7 4.6 1.1 6.5L12 17.3l-5.8 3.1 1.1-6.5-4.7-4.6 6.5-.9L12 2.5z" />
      </svg>
    );
  }
  return (
    <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M20 6 9 17l-5-5" />
    </svg>
  );
}

export function RewardOverlay({
  open,
  variant,
  title,
  subtitle,
  badgeText,
  solutionBox,
  monsterDistance,
  ctaLabel,
  ctaHref,
  secondaryLabel,
  onCtaClick,
  onClose,
}: {
  open: boolean;
  variant: OverlayVariant;
  title: string;
  subtitle: string;
  badgeText: string;
  solutionBox?: string | null;
  monsterDistance?: number;
  ctaLabel: string;
  ctaHref?: string;
  secondaryLabel?: string;
  onCtaClick?: () => void;
  onClose: () => void;
}) {
  if (!open) return null;

  const showConfetti = variant === "mission" || variant === "week";
  const cardCls =
    variant === "regenerate"
      ? "reward-card is-regenerate"
      : variant === "auto_advance"
        ? "reward-card is-advance"
        : "reward-card";
  const burstCls =
    variant === "regenerate"
      ? "reward-burst is-regenerate"
      : variant === "auto_advance"
        ? "reward-burst is-advance"
        : "reward-burst";
  const badgeCls =
    variant === "regenerate"
      ? "badge badge-danger"
      : variant === "auto_advance"
        ? "badge badge-warn"
        : "badge badge-pass";

  return (
    <div
      className="reward-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={onClose}
    >
      <div className={cardCls} onClick={(e) => e.stopPropagation()}>
        {showConfetti ? (
          <div className="confetti-layer" aria-hidden="true">
            {CONFETTI_PIECES.map((piece, idx) => (
              <span
                key={idx}
                className="confetti-piece"
                style={{
                  left: piece.left,
                  animationDelay: piece.delay,
                  background: piece.color,
                }}
              />
            ))}
          </div>
        ) : null}

        <div className={burstCls} aria-hidden="true">
          <BurstIcon variant={variant} />
        </div>

        <div className="row" style={{ justifyContent: "center" }}>
          <span className={badgeCls}>{badgeText}</span>
          {monsterDistance !== undefined ? (
            <span className={`badge ${monsterDistance === 0 ? "badge-danger" : "badge-green"}`}>
              Glitch Hound Lead: {monsterDistance}m
            </span>
          ) : null}
        </div>

        <h2>{title}</h2>
        <div className="muted" style={{ maxWidth: "46ch", textAlign: "center" }}>
          <FormattedSolution text={subtitle} />
        </div>

        {solutionBox ? (
          <div className="solution-box" style={{ textAlign: "left" }}>
            <strong>How to Solve This</strong>
            <FormattedSolution text={solutionBox} />
          </div>
        ) : null}

        <div className="row" style={{ justifyContent: "center", marginTop: 6 }}>
          {ctaHref ? (
            <Link href={ctaHref} className="btn btn-green" onClick={onClose}>
              {ctaLabel}
            </Link>
          ) : (
            <button
              type="button"
              className="btn btn-green"
              onClick={() => {
                onCtaClick?.();
                onClose();
              }}
            >
              {ctaLabel}
            </button>
          )}
          <button type="button" className="btn btn-outline" onClick={onClose}>
            {secondaryLabel ?? "Keep Reviewing"}
          </button>
        </div>
      </div>
    </div>
  );
}
