"use client";

import Link from "next/link";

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

export function RewardOverlay({
  open,
  variant,
  title,
  subtitle,
  badgeText,
  monsterDistance,
  ctaLabel,
  ctaHref,
  onCtaClick,
  onClose,
}: {
  open: boolean;
  variant: "mission" | "week";
  title: string;
  subtitle: string;
  badgeText: string;
  monsterDistance?: number;
  ctaLabel: string;
  ctaHref?: string;
  onCtaClick?: () => void;
  onClose: () => void;
}) {
  if (!open) return null;

  return (
    <div
      className="reward-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={onClose}
    >
      <div className="reward-card" onClick={(e) => e.stopPropagation()}>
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

        <div className="reward-burst" aria-hidden="true">
          {variant === "week" ? "★" : "✓"}
        </div>

        <div className="row" style={{ justifyContent: "center" }}>
          <span className="badge badge-pass">{badgeText}</span>
          {monsterDistance !== undefined ? (
            <span className="badge badge-green">Glitch Hound Lead: {monsterDistance}m</span>
          ) : null}
        </div>

        <h2>{title}</h2>
        <p className="muted" style={{ maxWidth: "40ch" }}>
          {subtitle}
        </p>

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
            Keep Reviewing
          </button>
        </div>
      </div>
    </div>
  );
}
