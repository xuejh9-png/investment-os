import { useEffect } from "react";
import { AppShell } from "./components/AppShell";
import { AppProvider, useApp } from "./state/app";
import { useRoute, type Route } from "./router";

function RoutedApp() {
  const [route, navigate] = useRoute();
  const { setPaletteOpen, setNotificationsOpen, openDetail } = useApp();

  // Close transient overlays when the route changes, so a deep link never lands behind a drawer.
  useEffect(() => {
    setPaletteOpen(false);
    setNotificationsOpen(false);
    openDetail(null);
  }, [route, setPaletteOpen, setNotificationsOpen, openDetail]);

  return <AppShell route={route as Route} navigate={navigate} />;
}

export default function App() {
  return (
    <AppProvider>
      <RoutedApp />
    </AppProvider>
  );
}
