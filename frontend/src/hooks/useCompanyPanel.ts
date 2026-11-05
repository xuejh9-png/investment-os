import { useEffect, useState } from "react";
import { fetchCompanyPanel } from "../api/company";
import type { CompanyPanel } from "../lib/company";

/** 每个标的只取一次事实面板；切换标的中途返回的结果会被丢弃。 */
export function useCompanyPanel(symbol?: string): {
  panel: CompanyPanel | null;
  error: string | null;
  loading: boolean;
} {
  const [panel, setPanel] = useState<CompanyPanel | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!symbol) {
      setPanel(null);
      setError(null);
      setLoading(false);
      return;
    }
    let alive = true;
    setLoading(true);
    setError(null);
    setPanel(null);
    fetchCompanyPanel(symbol)
      .then((data) => {
        if (alive) setPanel(data);
      })
      .catch((err: unknown) => {
        if (alive) setError(err instanceof Error ? err.message : "财务事实读取失败");
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [symbol]);

  return { panel, error, loading };
}
