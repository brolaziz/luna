import { NextResponse } from "next/server";

import { stateColl } from "@/lib/collections";
import { getMongoDb } from "@/lib/mongo";
import { schedulePresetUntil } from "@/lib/schedule";

import { panelUserId } from "../_auth";

type Body = {
  action: "open" | "off" | "until";
  hhmm?: string;
};

export async function POST(req: Request) {
  const uid = await panelUserId(req);
  if (uid instanceof NextResponse) return uid;
  let body: Body;
  try {
    body = (await req.json()) as Body;
  } catch {
    return NextResponse.json({ error: "JSON kerak" }, { status: 400 });
  }
  const tz = (process.env.LUNA_TIMEZONE ?? "Asia/Tashkent").trim() || "Asia/Tashkent";
  const db = await getMongoDb();
  type LunaStateDoc = {
    _id: string;
    is_active?: boolean;
    active_until?: Date | null;
  };
  const coll = db.collection<LunaStateDoc>(stateColl());

  if (body.action === "open") {
    await coll.updateOne(
      { _id: "singleton" },
      { $set: { is_active: true, active_until: null } },
      { upsert: true },
    );
    return NextResponse.json({ ok: true });
  }
  if (body.action === "off") {
    await coll.updateOne(
      { _id: "singleton" },
      { $set: { is_active: false, active_until: null } },
      { upsert: true },
    );
    return NextResponse.json({ ok: true });
  }
  if (body.action === "until") {
    const raw = (body.hhmm ?? "").replace(/\D/g, "");
    if (raw.length !== 4) {
      return NextResponse.json({ error: "hhmm 4 raqam (masalan 1800)" }, { status: 400 });
    }
    const hh = parseInt(raw.slice(0, 2), 10);
    const mm = parseInt(raw.slice(2, 4), 10);
    const until = schedulePresetUntil(hh, mm, tz);
    if (!until) {
      return NextResponse.json({ error: "Vaqt noto'g'ri" }, { status: 400 });
    }
    await coll.updateOne(
      { _id: "singleton" },
      { $set: { is_active: true, active_until: until } },
      { upsert: true },
    );
    return NextResponse.json({ ok: true, active_until: until.toISOString() });
  }
  return NextResponse.json({ error: "action" }, { status: 400 });
}
