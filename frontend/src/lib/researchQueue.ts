/** App-local pending research. Never rewrites a dossier or a valuation worksheet. */
import type { ValueCandidate } from "../api/research.ts";

export type QueueMode = "live_backend" | "design_fixture" | "backend_unavailable";
export interface QueueEntry { candidate: ValueCandidate; addedAt: string; active: boolean }
export interface QueueStorage { getItem(key: string): string | null; setItem(key: string, value: string): void }
export const queueKey = (mode: QueueMode) => `ios3.researchQueue.v1.${mode === "design_fixture" ? "design" : "live"}`;

function validCandidate(value: unknown): value is ValueCandidate {
  if (!value || typeof value !== "object") return false;
  const c = value as ValueCandidate;
  return /^[0-9]{6}$/.test(c.symbol) && typeof c.name === "string" && !!c.name &&
    typeof c.source === "string" && !!c.source && typeof c.risk === "string" &&
    typeof c.thesis === "string" && typeof c.rule_version === "string" &&
    /^\d{4}-\d{2}-\d{2}$/.test(c.data_as_of) && !Number.isNaN(Date.parse(c.data_as_of)) &&
    new Date(c.data_as_of).toISOString().slice(0, 10) === c.data_as_of &&
    Number.isFinite(c.price) && c.price > 0 && c.is_demo === false &&
    Array.isArray(c.signals) && c.signals.length > 0 && c.signals.every(s => typeof s === "string");
}

export function readQueue(storage: QueueStorage, mode: QueueMode): QueueEntry[] {
  const raw = storage.getItem(queueKey(mode));
  if (raw === null) return [];
  let parsed;
  try { parsed = JSON.parse(raw); } catch { throw new Error("待研究列表无法读取，原记录已保留，请先恢复本机存储"); }
  if (parsed?.version !== 1 || !Array.isArray(parsed.entries) ||
      !parsed.entries.every((e: QueueEntry) => e && validCandidate(e.candidate) &&
        typeof e.active === "boolean" && typeof e.addedAt === "string") ||
      new Set(parsed.entries.map((e: QueueEntry) => e.candidate.symbol)).size !== parsed.entries.length) {
    throw new Error("待研究列表格式或版本不受支持，原记录已保留");
  }
  return parsed.entries as QueueEntry[];
}

function save(storage: QueueStorage, mode: QueueMode, entries: QueueEntry[]) {
  const raw = JSON.stringify({ version: 1, entries });
  storage.setItem(queueKey(mode), raw);
  if (storage.getItem(queueKey(mode)) !== raw) throw new Error("未能确认保存结果，请检查本机存储后重试");
  return entries;
}

export function enqueue(storage: QueueStorage, mode: QueueMode, candidates: ValueCandidate[], now = new Date()): QueueEntry[] {
  if (mode !== "live_backend") throw new Error("只有真实数据连接才能加入正式待研究列表");
  const existing = readQueue(storage, mode);
  const today = now.toLocaleDateString("sv-SE", { timeZone: "Asia/Shanghai" });
  if (!candidates.length || candidates.some(c => !validCandidate(c) ||
    c.data_as_of > today || Date.parse(today) - Date.parse(c.data_as_of) > 4 * 86400000)) {
    throw new Error("候选日期无效、已过期或数据不可信，请刷新筛选后再确认");
  }
  const merged = new Map(existing.map(e => [e.candidate.symbol, e]));
  for (const c of candidates) {
    const first = merged.get(c.symbol);
    merged.set(c.symbol, first ? { ...first, active: true } : { candidate: c, addedAt: now.toISOString(), active: true });
  }
  return save(storage, mode, [...merged.values()]);
}

export function archiveCandidate(storage: QueueStorage, mode: QueueMode, symbol: string): QueueEntry[] {
  const entries = readQueue(storage, mode).map(e => e.candidate.symbol === symbol ? { ...e, active: false } : e);
  return save(storage, mode, entries);
}
