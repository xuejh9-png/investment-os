/**
 * Minimal hash router.
 *
 * Hash routing is a deliberate choice: the deliverable must open correctly when the
 * HTML file is double-clicked over file:// (no server, no history API). It also gives a
 * real, inspectable URL that changes on navigation, which UI-03 requires
 * ("URL/客户端路由、标题和页面主体真正切换，不是只能看截图").
 */

import { useCallback, useEffect, useState } from "react";

export type RouteName =
  | "today"
  | "holdings"
  | "quotes"
  | "market"
  | "quant"
  | "research"
  | "opportunities"
  | "review"
  | "settings";

export interface Route {
  name: RouteName;
  /** Present on the research detail route, e.g. `#/research/000538`. */
  symbol?: string;
}

export const NAV_ROUTES: { name: RouteName; label: string }[] = [
  { name: "today", label: "今日" },
  { name: "holdings", label: "持仓" },
  { name: "quotes", label: "行情" },
  { name: "market", label: "市场状态" },
  { name: "quant", label: "量化研究" },
  { name: "opportunities", label: "机会雷达" },
  { name: "research", label: "研究" },
  { name: "review", label: "复盘" },
];

export function routeToHash(route: Route): string {
  if (route.name === "research" && route.symbol) return `#/research/${encodeURIComponent(route.symbol)}`;
  return `#/${route.name}`;
}

export function parseHash(hash: string): Route {
  const clean = hash.replace(/^#\/?/, "");
  const [head, tail] = clean.split("/");
  const name = (head || "today") as RouteName;
  switch (name) {
    case "holdings":
      return { name: "holdings" };
    case "quotes":
      return { name: "quotes" };
    case "market":
      return { name: "market" };
    case "quant":
      return { name: "quant" };
    case "research":
      return tail ? { name: "research", symbol: decodeURIComponent(tail) } : { name: "research" };
    case "opportunities":
      return { name: "opportunities" };
    case "review":
      return { name: "review" };
    case "settings":
      return { name: "settings" };
    case "today":
    default:
      return { name: "today" };
  }
}

export function useRoute(): [Route, (route: Route) => void] {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash));

  useEffect(() => {
    const onHashChange = () => setRoute(parseHash(window.location.hash));
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const navigate = useCallback((next: Route) => {
    const hash = routeToHash(next);
    if (window.location.hash === hash) {
      setRoute(next);
      return;
    }
    window.location.hash = hash;
    // Some embedded browsers do not emit hashchange for programmatic assignment.
    setRoute(next);
  }, []);

  return [route, navigate];
}
