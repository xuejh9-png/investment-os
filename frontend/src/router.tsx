/** Minimal hash router for file:// previews and the native WebView. */
import { useCallback, useEffect, useState } from "react";
import { parseHash, routeToHash, type Route } from "./lib/routes";
export { NAV_ROUTES, parseHash, routeToHash, type Route, type RouteName } from "./lib/routes";

function readLocation(): Route {
  const route = parseHash(window.location.hash);
  // Replace obsolete deep links so reload/back cannot resurrect the experiment page.
  if (/^#\/?quant(?:\/|$)/.test(window.location.hash)) {
    window.history.replaceState(null, "", routeToHash(route));
  }
  return route;
}

export function useRoute(): [Route, (route: Route) => void] {
  const [route, setRoute] = useState<Route>(readLocation);
  useEffect(() => {
    const onHashChange = () => setRoute(readLocation());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);
  const navigate = useCallback((next: Route) => {
    const hash = routeToHash(next);
    if (window.location.hash !== hash) window.location.hash = hash;
    setRoute(next);
  }, []);
  return [route, navigate];
}
