/**
 * Shared quote-board polling hook.
 *
 * Both the full 「行情」 page and the compact strip on 「今日」 need the same board,
 * same cadence and same failure behaviour. Keeping the timer here avoids two copies of
 * the visibility/polling logic drifting apart.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { QuoteBoard } from "../types";
import { pollIntervalMs } from "./quotes";

export interface QuoteBoardState {
  board: QuoteBoard | null;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

export function useQuoteBoard(symbols: string[]): QuoteBoardState {
  const [board, setBoard] = useState<QuoteBoard | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mounted = useRef(true);
  const inFlight = useRef(false);

  const load = useCallback(
    async (force = false) => {
      if (inFlight.current) return;
      inFlight.current = true;
      setLoading(true);
      try {
        const next = await api.getQuotes(symbols, force);
        if (!mounted.current) return;
        setBoard(next);
        setError(null);
      } catch (reason) {
        if (!mounted.current) return;
        setError(reason instanceof Error ? reason.message : "行情加载失败");
      } finally {
        inFlight.current = false;
        if (mounted.current) setLoading(false);
      }
    },
    [symbols],
  );

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    const schedule = () => {
      if (cancelled) return;
      const state = board?.market_state ?? "closed";
      timer = window.setTimeout(() => void tick(), pollIntervalMs(state));
    };
    const tick = async () => {
      if (cancelled) return;
      if (document.visibilityState === "visible") await load();
      schedule();
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") void load();
    };

    void load();
    schedule();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [load, board?.market_state]);

  const refresh = useCallback(() => {
    void load(true);
  }, [load]);

  return { board, loading, error, refresh };
}
