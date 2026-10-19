/**
 * App shell: persistent sidebar + top toolbar + routed content, with the two drawers and
 * the ⌘K palette mounted once at the shell level.
 */

import { useEffect } from "react";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";
import { CommandPalette } from "./CommandPalette";
import { NotificationDrawer, SecurityDrawer } from "./Drawers";
import { useApp } from "../state/app";
import type { Route } from "../router";
import { Holdings } from "../pages/Holdings";
import { Market } from "../pages/Market";
import { Opportunities } from "../pages/Opportunities";
import { Quant } from "../pages/Quant";
import { Quotes } from "../pages/Quotes";
import { Research } from "../pages/Research";
import { Review } from "../pages/Review";
import { Settings } from "../pages/Settings";
import { Today } from "../pages/Today";

export function AppShell({ route, navigate }: { route: Route; navigate: (route: Route) => void }) {
  const { paletteOpen, setPaletteOpen, setNotificationsOpen } = useApp();

  // Global shortcuts: ⌘K / Ctrl+K opens search, Esc closes whatever is on top.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen(!paletteOpen);
        return;
      }
      if (e.key === "Escape") {
        if (paletteOpen) setPaletteOpen(false);
        setNotificationsOpen(false);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [paletteOpen, setPaletteOpen, setNotificationsOpen]);

  return (
    <div className="flex h-full min-h-0">
      <Sidebar route={route} navigate={navigate} onOpenSearch={() => setPaletteOpen(true)} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar route={route} onOpenSearch={() => setPaletteOpen(true)} />
        <main className="min-h-0 flex-1 overflow-y-auto scroll-quiet bg-bg">
          <PageContent route={route} navigate={navigate} />
        </main>
      </div>

      <CommandPalette navigate={navigate} />
      <NotificationDrawer navigate={navigate} />
      <SecurityDrawer navigate={navigate} />
    </div>
  );
}

function PageContent({ route, navigate }: { route: Route; navigate: (route: Route) => void }) {
  switch (route.name) {
    case "holdings":
      return <Holdings navigate={navigate} />;
    case "quotes":
      return <Quotes />;
    case "market":
      return <Market />;
    case "quant":
      return <Quant />;
    case "research":
      return <Research route={route} navigate={navigate} />;
    case "opportunities":
      return <Opportunities navigate={navigate} />;
    case "review":
      return <Review navigate={navigate} />;
    case "settings":
      return <Settings />;
    case "today":
    default:
      return <Today navigate={navigate} />;
  }
}
