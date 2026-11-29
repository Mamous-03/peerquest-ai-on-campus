"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { MonsterCaughtModal } from "@/components/MonsterCaughtModal";
import type { LearnerId } from "@/lib/api";
import { usePeerQuest } from "@/lib/peerquest";

const NAV_LINKS = [
  { href: "/", label: "My Quest" },
  { href: "/progress", label: "Progress & Notes" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const {
    learnerId,
    setLearnerId,
    health,
    weeksData,
    traces,
    backendOnline,
    error,
    resetting,
    resetDemo,
    refreshAll,
  } = usePeerQuest();

  const [menuOpen, setMenuOpen] = useState(false);
  const [traceOpen, setTraceOpen] = useState(false);
  const monsterDistance = weeksData?.monster_distance ?? 65;
  const monsterCaught = Boolean(weeksData?.monster_caught || monsterDistance === 0);
  const escapedVault = Boolean(weeksData?.escaped_vault);

  return (
    <div>
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>

      <header className={menuOpen ? "topbar is-open" : "topbar"}>
        <div className="topbar-inner">
          <Link href="/" className="brand-link" onClick={() => setMenuOpen(false)}>
            <span className="brand-mark-wrap">
              <img src="/peerquest-mark.png" alt="" className="brand-mark-img" />
            </span>
            <span className="brand-wordmark">
              Peer<span className="brand-wordmark-accent">Quest</span>
            </span>
          </Link>

          <button
            type="button"
            className="menu-btn"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((v) => !v)}
          >
            {menuOpen ? "Close" : "Menu"}
          </button>

          <nav className="nav-links" aria-label="Main navigation">
            {NAV_LINKS.map((item) => {
              const isActive =
                item.href === "/"
                  ? pathname === "/" || pathname.startsWith("/week")
                  : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={isActive ? "nav-item is-active" : "nav-item"}
                  onClick={() => setMenuOpen(false)}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>

          <div className="topbar-tools">
            <span
              className={`hound-pill ${
                escapedVault
                  ? "is-escaped"
                  : monsterCaught || monsterDistance <= 35
                    ? "is-danger"
                    : ""
              }`}
              title="Distance ahead of The Off-by-One Glitch Hound"
            >
              <img src="/story/hound-avatar.png" alt="" className="hound-pill-avatar" />
              {escapedVault
                ? "Vault Escaped!"
                : monsterCaught
                  ? "0m · Caught!"
                  : `${monsterDistance}m Lead`}
            </span>

            <select
              aria-label="Active demo student"
              className="learner-select"
              value={learnerId}
              onChange={(e) => setLearnerId(e.target.value as LearnerId)}
            >
              <option value="student_a">Maya (Path A · Confident)</option>
              <option value="student_b">Jonas (Path B · Pushback Risk)</option>
            </select>

            <button
              type="button"
              className="btn btn-outline btn-sm"
              disabled={resetting || !backendOnline}
              onClick={() => void resetDemo()}
            >
              {resetting ? "Resetting..." : "Reset Demo"}
            </button>

            <button
              type="button"
              className="btn btn-outline btn-sm"
              onClick={() => setTraceOpen(true)}
            >
              <span
                style={{
                  width: 8,
                  height: 8,
                  borderRadius: "50%",
                  background: backendOnline ? "#16a34a" : "#dc2626",
                  display: "inline-block",
                }}
                aria-hidden="true"
              />
              Agent Trace ({traces?.traces.length ?? 0})
            </button>
          </div>
        </div>
      </header>

      <main id="main-content" className="page-shell">
        {!backendOnline && error ? (
          <div className="alert alert-danger spread" role="alert">
            <span>{error}</span>
            <button
              type="button"
              className="btn btn-outline btn-sm"
              onClick={() => void refreshAll()}
            >
              Retry
            </button>
          </div>
        ) : null}

        {children}
      </main>

      {traceOpen ? (
        <div
          className="drawer-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Reply Agent Trace Drawer"
          onClick={() => setTraceOpen(false)}
        >
          <aside className="drawer-panel" onClick={(e) => e.stopPropagation()}>
            <div className="spread">
              <div>
                <h2>Reply Agent Architecture</h2>
                <p className="muted">Live Orchestrator, Guardrails, Tools, and Memory logs</p>
              </div>
              <button
                type="button"
                className="btn btn-outline btn-sm"
                onClick={() => setTraceOpen(false)}
              >
                Close
              </button>
            </div>

            <div className="card-soft">
              <strong>Runtime Stack</strong>
              <p className="muted">
                Status: {backendOnline ? "Online" : "Offline"} | LLM:{" "}
                {health?.llm_provider ?? "bedrock"} | Memory:{" "}
                {health?.storage_mode ?? "memory"} | Notes:{" "}
                {health?.s3_ready ? "S3" : "Local"}
              </p>
            </div>

            <div className="card-dashed">
              <strong>Agent Tools ({traces?.tools.length ?? 0})</strong>
              {(traces?.tools ?? []).map((t) => (
                <div key={t.name} style={{ fontSize: "0.86rem" }}>
                  <strong>{t.name}</strong>: <span className="muted">{t.description}</span>
                </div>
              ))}
            </div>

            <div className="stack" style={{ gap: 8 }}>
              <strong>Recent Agent Steps ({traces?.traces.length ?? 0})</strong>
              {(traces?.traces ?? []).length === 0 ? (
                <p className="muted">Run any mission step to inspect live traces here.</p>
              ) : (
                (traces?.traces ?? []).map((item) => (
                  <div key={item.trace_id} className="card-soft" style={{ gap: 4 }}>
                    <div className="spread">
                      <strong>{item.action}</strong>
                      <span
                        className={`badge ${item.guardrail_triggered ? "badge-warn" : "badge-pass"}`}
                      >
                        {item.tool_used}
                      </span>
                    </div>
                    <p style={{ fontSize: "0.85rem" }}>{item.plan}</p>
                    <p className="muted" style={{ fontSize: "0.84rem" }}>
                      {item.outcome} (steps {item.step_count}/{item.step_budget})
                    </p>
                  </div>
                ))
              )}
            </div>
          </aside>
        </div>
      ) : null}
      <MonsterCaughtModal />
    </div>
  );
}
