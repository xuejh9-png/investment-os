/**
 * App-wide state: theme, sidebar, review scenario, drawers, and the small amount of
 * local, session-only mutation the prototype needs (mark read / acknowledge / defer).
 *
 * Nothing here touches a database. Local mutations live in React state and reset on
 * reload — which is the honest behaviour for a design prototype.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { api } from "../api/client";
import type { AppData, EventReviewState, ScenarioKey } from "../types";

export type ThemeMode = "light" | "dark" | "system";

const LS = {
  theme: "ios3.theme",
  sidebar: "ios3.sidebar",
  scenario: "ios3.scenario",
  density: "ios3.density",
} as const;

function readLS<T extends string>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(key);
    return (raw as T) ?? fallback;
  } catch {
    return fallback;
  }
}

function writeLS(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    /* storage may be unavailable under some file:// configurations; ignore */
  }
}

export interface AppContextValue {
  theme: ThemeMode;
  resolvedTheme: "light" | "dark";
  setTheme: (mode: ThemeMode) => void;
  toggleTheme: () => void;

  sidebarCollapsed: boolean;
  setSidebarCollapsed: (collapsed: boolean) => void;
  toggleSidebar: () => void;

  scenario: ScenarioKey;
  setScenario: (scenario: ScenarioKey) => void;
  /** Review-only affordance: how many priority items the reviewer wants to see. */
  density: "comfortable" | "compact";
  setDensity: (density: "comfortable" | "compact") => void;

  data: AppData;
  /** Session-local overrides, keyed by event id. */
  eventStates: Record<string, EventReviewState>;
  setEventState: (eventId: string, state: EventReviewState) => void;
  readNotificationIds: string[];
  markNotificationRead: (id: string) => void;

  paletteOpen: boolean;
  setPaletteOpen: (open: boolean) => void;
  notificationsOpen: boolean;
  setNotificationsOpen: (open: boolean) => void;
  /** Symbol of the security detail drawer, or null when closed. */
  detailSymbol: string | null;
  openDetail: (symbol: string | null) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

function systemPrefersDark(): boolean {
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;
}

/**
 * Review deep links: `?theme=dark&scenario=source_outage` and `#/research/000538`.
 *
 * These exist so a reviewer (or a screenshot script) can land on an exact, reproducible
 * state without clicking. They also make the prototype shareable as a plain URL.
 */
function urlParam(name: string): string | null {
  try {
    return new URLSearchParams(window.location.search).get(name);
  } catch {
    return null;
  }
}

const SCENARIO_KEYS: ScenarioKey[] = [
  "healthy",
  "event_found",
  "duplicate_event",
  "source_outage",
  "screenshot_only",
];

function initialTheme(): ThemeMode {
  const fromUrl = urlParam("theme");
  if (fromUrl === "light" || fromUrl === "dark" || fromUrl === "system") return fromUrl;
  return readLS<ThemeMode>(LS.theme, "system");
}

function initialScenario(): ScenarioKey {
  const fromUrl = urlParam("scenario");
  if (fromUrl && (SCENARIO_KEYS as string[]).includes(fromUrl)) return fromUrl as ScenarioKey;
  const stored = readLS<ScenarioKey>(LS.scenario, "event_found");
  return (SCENARIO_KEYS as string[]).includes(stored) ? stored : "event_found";
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemeMode>(() => initialTheme());
  const [systemDark, setSystemDark] = useState<boolean>(() => systemPrefersDark());
  const [sidebarCollapsed, setSidebarCollapsedState] = useState<boolean>(
    () => readLS<"0" | "1">(LS.sidebar, "0") === "1",
  );
  const [scenario, setScenarioState] = useState<ScenarioKey>(() => initialScenario());
  const [density, setDensityState] = useState<"comfortable" | "compact">(() =>
    readLS<"comfortable" | "compact">(LS.density, "comfortable") === "compact" ? "compact" : "comfortable",
  );

  const [eventStates, setEventStates] = useState<Record<string, EventReviewState>>({});
  const [readNotificationIds, setReadNotificationIds] = useState<string[]>([]);

  const [paletteOpen, setPaletteOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [detailSymbol, setDetailSymbol] = useState<string | null>(null);

  // Follow the OS when the mode is "system".
  useEffect(() => {
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    if (!mq) return;
    const handler = (e: MediaQueryListEvent) => setSystemDark(e.matches);
    mq.addEventListener("change", handler);
    return () => mq.removeEventListener("change", handler);
  }, []);

  const resolvedTheme: "light" | "dark" = theme === "system" ? (systemDark ? "dark" : "light") : theme;

  useEffect(() => {
    document.documentElement.classList.toggle("dark", resolvedTheme === "dark");
  }, [resolvedTheme]);

  // The data seam is async by contract (it will become HTTP later). The fixture client
  // resolves on the next microtask, so the splash below is on screen for one frame.
  const [data, setData] = useState<AppData | null>(null);
  useEffect(() => {
    let alive = true;
    setData(null);
    api.getSnapshot(scenario).then((snapshot) => {
      if (alive) setData(snapshot);
    });
    return () => {
      alive = false;
    };
  }, [scenario]);

  const setTheme = useCallback((mode: ThemeMode) => {
    setThemeState(mode);
    writeLS(LS.theme, mode);
  }, []);

  const toggleTheme = useCallback(() => {
    setThemeState((prev) => {
      const next: ThemeMode = (prev === "system" ? (systemDark ? "dark" : "light") : prev) === "dark" ? "light" : "dark";
      writeLS(LS.theme, next);
      return next;
    });
  }, [systemDark]);

  const setSidebarCollapsed = useCallback((collapsed: boolean) => {
    setSidebarCollapsedState(collapsed);
    writeLS(LS.sidebar, collapsed ? "1" : "0");
  }, []);

  const toggleSidebar = useCallback(() => setSidebarCollapsed(!sidebarCollapsed), [setSidebarCollapsed, sidebarCollapsed]);

  const setScenario = useCallback((next: ScenarioKey) => {
    setScenarioState(next);
    writeLS(LS.scenario, next);
    // Reset session-local review overrides so a scenario flip is reproducible.
    setEventStates({});
    setReadNotificationIds([]);
  }, []);

  const setDensity = useCallback((next: "comfortable" | "compact") => {
    setDensityState(next);
    writeLS(LS.density, next);
  }, []);

  const setEventState = useCallback((eventId: string, state: EventReviewState) => {
    setEventStates((prev) => ({ ...prev, [eventId]: state }));
  }, []);

  const markNotificationRead = useCallback((id: string) => {
    setReadNotificationIds((prev) => (prev.includes(id) ? prev : [...prev, id]));
  }, []);

  const openDetail = useCallback((symbol: string | null) => setDetailSymbol(symbol), []);

  const value: AppContextValue = {
    theme,
    resolvedTheme,
    setTheme,
    toggleTheme,
    sidebarCollapsed,
    setSidebarCollapsed,
    toggleSidebar,
    scenario,
    setScenario,
    density,
    setDensity,
    data: data as AppData,
    eventStates,
    setEventState,
    readNotificationIds,
    markNotificationRead,
    paletteOpen,
    setPaletteOpen,
    notificationsOpen,
    setNotificationsOpen,
    detailSymbol,
    openDetail,
  };

  if (!data) {
    return (
      <AppContext.Provider value={value}>
        <div className="flex h-full items-center justify-center bg-bg text-text-muted">正在载入设计演示数据…</div>
      </AppContext.Provider>
    );
  }

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside <AppProvider>");
  return ctx;
}
