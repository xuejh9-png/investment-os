/** Route contract shared by the shell and deep-link regression tests. */
export type RouteName = "today" | "holdings" | "quotes" | "market" | "research" | "opportunities" | "review" | "settings";
export interface Route { name: RouteName; symbol?: string }

export const NAV_ROUTES: { name: RouteName; label: string }[] = [
  { name: "today", label: "今日" },
  { name: "holdings", label: "持仓" },
  { name: "quotes", label: "行情" },
  { name: "market", label: "市场状态" },
  { name: "opportunities", label: "机会雷达" },
  { name: "research", label: "研究" },
  { name: "review", label: "复盘" },
];

export function routeToHash(route: Route): string {
  if (route.name === "research" && route.symbol) return `#/research/${encodeURIComponent(route.symbol)}`;
  return `#/${route.name}`;
}

export function parseHash(hash: string): Route {
  const [head, tail] = hash.replace(/^#\/?/, "").split("/");
  if (head === "quant") return { name: "opportunities" };
  if (head === "research") {
    try { return tail ? { name: "research", symbol: decodeURIComponent(tail) } : { name: "research" }; }
    catch { return { name: "research" }; }
  }
  if (head === "settings" || NAV_ROUTES.some(r => r.name === head)) return { name: head as RouteName };
  return { name: "today" };
}
