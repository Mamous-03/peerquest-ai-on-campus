"use client";

export function ChaseHud({
  monsterName,
  monsterDistance,
  escapedVault,
  monsterCaught = false,
  compact = false,
}: {
  monsterName: string;
  monsterDistance: number;
  escapedVault: boolean;
  monsterCaught?: boolean;
  compact?: boolean;
}) {
  const isCaught = Boolean(monsterCaught || monsterDistance === 0) && !escapedVault;
  const dangerChase = (monsterDistance <= 35 || isCaught) && !escapedVault;
  const houndPct = escapedVault
    ? 0
    : Math.max(0, Math.min(100, 100 - monsterDistance));

  const statusCopy = escapedVault
    ? "Vault escaped! You cleared every wing ahead of the Glitch Hound."
    : isCaught
      ? "The Glitch Hound caught up to 0m! Clear the escape challenge to break free."
      : dangerChase
        ? "Warning: The Glitch Hound is closing in. Pass your next door carefully."
        : "Pass doors and hold firm against Alex to push your lead toward 100m.";

  const badgeText = escapedVault
    ? "Escaped · 100m"
    : isCaught
      ? "0m · Caught!"
      : `${monsterDistance}m / 100m lead`;

  return (
    <div className="chase-hud">
      <div className="spread" style={{ gap: 12, flexWrap: "wrap" }}>
        <div>
          <strong>{compact ? `${monsterName} Distance` : `${monsterName} Chase`}</strong>
          {!compact ? (
            <p className="muted" style={{ fontSize: "0.86rem", marginTop: 2 }}>
              {statusCopy}
            </p>
          ) : null}
        </div>
        <span
          className={`badge ${
            escapedVault ? "badge-pass" : dangerChase ? "badge-danger" : "badge-green"
          }`}
        >
          {badgeText}
        </span>
      </div>

      <div
        className="chase-lane"
        role="img"
        aria-label={`${monsterName} chase progress: ${badgeText}`}
      >
        <div className="chase-rail">
          <div
            className="chase-pursuit"
            style={{ width: `${houndPct}%` }}
          />
          <div
            className={`chase-lead-fill ${dangerChase ? "is-danger" : ""}`}
            style={{
              left: `${houndPct}%`,
              width: `${100 - houndPct}%`,
            }}
          />
        </div>

        <div
          className={`chase-hound-token ${dangerChase ? "is-danger" : ""}`}
          style={{ left: `calc(20px + (100% - 40px) * ${houndPct / 100})` }}
          title={`${monsterName}: ${monsterDistance}m behind you`}
        >
          <img
            src="/story/hound-avatar.png"
            alt={monsterName}
            className="chase-hound-img"
          />
        </div>

        <div className="chase-exit-token" title="Vault Exit (100m Safe)">
          <svg
            width="14"
            height="14"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
            <polyline points="16 17 21 12 16 7" />
            <line x1="21" x2="9" y1="12" y2="12" />
          </svg>
        </div>
      </div>

      <div className="chase-axis">
        <span>{monsterName}</span>
        <span>
          {escapedVault
            ? "Escaped Safely!"
            : isCaught
              ? "Caught at 0m!"
              : `${monsterDistance}m ahead`}
        </span>
        <span>Vault Exit</span>
      </div>
    </div>
  );
}
