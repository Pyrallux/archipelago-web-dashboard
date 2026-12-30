import { useEffect, useRef, useState } from "react";
import { useT } from "../i18n";

function formatElapsed(ms: number): string {
  const totalSeconds = Math.floor(ms / 1000);
  const h = Math.floor(totalSeconds / 3600);
  const m = Math.floor((totalSeconds % 3600) / 60);
  const s = totalSeconds % 60;
  return [h, m, s].map((n) => String(n).padStart(2, "0")).join(":");
}

// Speedrun-style stopwatch in the top bar: click toggles play/pause,
// double-click resets to zero. Isolated so ticking only re-renders this button.
export default function NavTimer() {
  const { t } = useT();
  const [running, setRunning] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const baseRef = useRef(0);   // elapsed ms accumulated before the current run segment
  const startRef = useRef(0);  // performance.now() when the current run segment started

  useEffect(() => {
    if (!running) return;
    const tick = () => setElapsedMs(baseRef.current + (performance.now() - startRef.current));
    tick();
    const id = setInterval(tick, 200);
    return () => clearInterval(id);
  }, [running]);

  function toggle() {
    if (running) {
      baseRef.current += performance.now() - startRef.current;
      setElapsedMs(baseRef.current);
      setRunning(false);
    } else {
      startRef.current = performance.now();
      setRunning(true);
    }
  }

  function reset(e: React.MouseEvent) {
    e.preventDefault();
    baseRef.current = 0;
    startRef.current = performance.now();
    setElapsedMs(0);
  }

  const display = formatElapsed(elapsedMs);
  // Grey when reset/idle, blue while paused, red once a running timer passes 8h, green otherwise.
  // Light-mode variants are darkened so they stay legible on the light pill.
  const colorClass =
    !running && elapsedMs === 0
      ? "text-[#737373] dark:text-[#a3a3a3]"
      : !running
        ? "text-[#2563eb] dark:text-[#66bdf5]"
        : elapsedMs >= 8 * 60 * 60 * 1000
          ? "text-[#dc2626] dark:text-[#e0655a]"
          : "text-[#15803d] dark:text-[#3ddc6a]";
  return (
    <button
      type="button"
      onClick={toggle}
      onDoubleClick={reset}
      title={t("nav.timer.hint")}
      aria-label={`${display} — ${t("nav.timer.hint")}`}
      className={`nav-timer inline-flex h-8 shrink-0 select-none items-center justify-center rounded-md border hair bg-surface px-2 font-mono text-xs font-bold leading-none tracking-tight ${colorClass} tabular-nums shadow-sm transition-colors duration-300 hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:px-2.5 sm:text-sm lg:h-12 lg:px-0 lg:text-[28px]`}
    >
      {display}
    </button>
  );
}
