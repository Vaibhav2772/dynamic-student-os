import Dexie, { type Table } from "dexie";
import type { DayTimetable } from "./types";

export interface CachedWeekRecord {
  id: string; // e.g. "current_week"
  cachedAt: string;
  days: DayTimetable[];
}

export interface PendingOfflineIOU {
  id?: number;
  client_offline_id: string;
  contact_id: number | null;
  contact_name: string | null;
  amount_inr: number;
  direction: "i_owe" | "they_owe";
  category: string;
  note: string | null;
  entry_date: string;
  createdAt: string;
}

class StudentOSOfflineDB extends Dexie {
  weekCache!: Table<CachedWeekRecord, string>;
  pendingIous!: Table<PendingOfflineIOU, number>;

  constructor() {
    super("DynamicStudentOSOfflineDB");
    this.version(1).stores({
      weekCache: "id, cachedAt",
      pendingIous: "++id, client_offline_id, createdAt",
    });
  }
}

let dbInstance: StudentOSOfflineDB | null = null;

function getOfflineDb(): StudentOSOfflineDB | null {
  if (typeof window === "undefined") return null;
  if (!dbInstance) {
    dbInstance = new StudentOSOfflineDB();
  }
  return dbInstance;
}

export async function saveWeekTimetableOffline(days: DayTimetable[]): Promise<void> {
  const db = getOfflineDb();
  if (!db) return;
  try {
    await db.weekCache.put({
      id: "current_week",
      cachedAt: new Date().toISOString(),
      days,
    });
  } catch {
    // Ignore IndexedDB quota/private-mode errors
  }
}

export async function loadCachedWeekTimetable(): Promise<CachedWeekRecord | null> {
  const db = getOfflineDb();
  if (!db) return null;
  try {
    return (await db.weekCache.get("current_week")) ?? null;
  } catch {
    return null;
  }
}

export async function enqueueOfflineIOU(
  item: Omit<PendingOfflineIOU, "id" | "client_offline_id" | "createdAt">
): Promise<PendingOfflineIOU> {
  const record: PendingOfflineIOU = {
    ...item,
    client_offline_id: `offline-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    createdAt: new Date().toISOString(),
  };
  const db = getOfflineDb();
  if (db) {
    await db.pendingIous.add(record);
  }
  return record;
}

export async function listPendingOfflineIOUs(): Promise<PendingOfflineIOU[]> {
  const db = getOfflineDb();
  if (!db) return [];
  try {
    return await db.pendingIous.toArray();
  } catch {
    return [];
  }
}

export async function clearSyncedOfflineIOUs(clientIds: string[]): Promise<void> {
  const db = getOfflineDb();
  if (!db || clientIds.length === 0) return;
  await db.pendingIous.where("client_offline_id").anyOf(clientIds).delete();
}
