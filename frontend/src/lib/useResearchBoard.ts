/**
 * Shared loader for the research board.
 *
 * Polls while a snapshot is being built (the first launch after an install has no
 * snapshot yet), then stops. Errors are surfaced, never replaced by placeholder zeroes.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { fetchResearchBoard, type ResearchBoard } from "../api/research";

export interface ResearchState {
  board: ResearchBoard | null;
  loading: boolean;
  error: string | null;
  reload: () => void;
}

export function useResearchBoard(): ResearchState {
  const [board, setBoard] = useState<ResearchBoard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<number | null>(null);
  const attempts = useRef(0);
  const alive = useRef(true);

  const clearTimer = () => {
    if (timer.current !== null) {
      window.clearTimeout(timer.current);
      timer.current = null;
    }
  };

  const load = useCallback(async (initial = false) => {
    if (initial) {
      setLoading(true);
      attempts.current = 0;
    }
    try {
      const data = await fetchResearchBoard();
      if (!alive.current) return;
      setBoard(data);
      setError(null);
      setLoading(false);
      const building = data.status === "NOT_READY" || data.build?.running;
      if (building && attempts.current < 90) {
        attempts.current += 1;
        clearTimer();
        timer.current = window.setTimeout(() => void load(false), 3000);
      }
    } catch (err) {
      if (!alive.current) return;
      setError(err instanceof Error ? err.message : String(err));
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    void load(true);
    return () => {
      alive.current = false;
      clearTimer();
    };
  }, [load]);

  return { board, loading, error, reload: () => void load(true) };
}

export function fmtPct(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

export function fmtNum(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return value.toLocaleString("zh-CN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtAmount(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  if (Math.abs(value) >= 1e8) return `${(value / 1e8).toFixed(1)} 亿`;
  if (Math.abs(value) >= 1e4) return `${(value / 1e4).toFixed(0)} 万`;
  return value.toFixed(0);
}
