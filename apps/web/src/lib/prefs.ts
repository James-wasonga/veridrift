"use client";

import { useSyncExternalStore } from "react";
import { SIDEBAR_KEY, THEME_KEY } from "./prefs-script";

/**
 * UI preferences stored on <html> attributes (set before first paint by the inline script in layout.tsx)
 * and persisted in localStorage. Reading through useSyncExternalStore keeps every consumer in sync.
 */
export type Theme = "dark" | "light";

function subscribe(cb: () => void) {
  const obs = new MutationObserver(cb);
  obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "data-sidebar"] });
  return () => obs.disconnect();
}

export function useTheme(): [Theme, (t: Theme) => void] {
  const theme = useSyncExternalStore(
    subscribe,
    () => (document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark"),
    () => "dark" as Theme,
  );
  const set = (t: Theme) => {
    document.documentElement.setAttribute("data-theme", t);
    try {
      localStorage.setItem(THEME_KEY, t);
    } catch {}
  };
  return [theme, set];
}

export function useSidebarCollapsed(): [boolean, (c: boolean) => void] {
  const collapsed = useSyncExternalStore(
    subscribe,
    () => document.documentElement.getAttribute("data-sidebar") === "collapsed",
    () => false,
  );
  const set = (c: boolean) => {
    if (c) document.documentElement.setAttribute("data-sidebar", "collapsed");
    else document.documentElement.removeAttribute("data-sidebar");
    try {
      localStorage.setItem(SIDEBAR_KEY, c ? "collapsed" : "expanded");
    } catch {}
  };
  return [collapsed, set];
}

/** Chart colours per theme (validated two-series palette; see globals.css). */
export function chartPalette(theme: Theme) {
  return theme === "light"
    ? { a: "#0d9488", b: "#4f46e5", grid: "#e8edf3", axis: "#5b6b82", tooltipBg: "#ffffff", tooltipBorder: "#e2e8f0", ink: "#0b1324", cursor: "#eef2f7", diag: "#94a3b8", area: "rgba(13,148,136,0.10)" }
    : { a: "#14b0a0", b: "#818cf8", grid: "#1f2b40", axis: "#94a3b8", tooltipBg: "#111827", tooltipBorder: "#34435c", ink: "#f8fafc", cursor: "#17233a", diag: "#475569", area: "rgba(20,176,160,0.14)" };
}
