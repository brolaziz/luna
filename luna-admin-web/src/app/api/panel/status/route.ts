import { NextResponse } from "next/server";

import { botMetaColl, stateColl } from "@/lib/collections";
import { getMongoDb } from "@/lib/mongo";

import { panelUserId } from "../_auth";

const STALE_MS = 90_000;

export async function GET(req: Request) {
  const auth = await panelUserId(req);
  if (auth instanceof NextResponse) return auth;
  try {
    const db = await getMongoDb();
    type StateDoc = {
      _id: string;
      is_active?: boolean;
      active_until?: Date | null;
    };
    type MetaDoc = { _id: string; last_seen_utc?: Date };
    const stDoc = await db
      .collection<StateDoc>(stateColl())
      .findOne({ _id: "singleton" });
    const meta = await db
      .collection<MetaDoc>(botMetaColl())
      .findOne({ _id: "singleton" });
    const isActive = stDoc?.is_active !== false;
    const activeUntil = stDoc?.active_until ?? null;
    const lastSeen = meta?.last_seen_utc ?? null;
    let botProcessOnline = false;
    if (lastSeen instanceof Date) {
      botProcessOnline = Date.now() - lastSeen.getTime() < STALE_MS;
    }
    const working =
      isActive &&
      (activeUntil == null ||
        (activeUntil instanceof Date && activeUntil.getTime() > Date.now()));
    return NextResponse.json({
      luna: {
        is_active: isActive,
        active_until: activeUntil instanceof Date ? activeUntil.toISOString() : null,
        working_hours_open: working,
      },
      bot_process: {
        online: botProcessOnline,
        last_seen_utc: lastSeen instanceof Date ? lastSeen.toISOString() : null,
      },
      server_time_utc: new Date().toISOString(),
    });
  } catch (e) {
    return NextResponse.json({ error: String(e) }, { status: 500 });
  }
}
