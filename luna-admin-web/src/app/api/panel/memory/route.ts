import { NextResponse } from "next/server";

import { chatHistoryColl } from "@/lib/collections";
import { getMongoDb } from "@/lib/mongo";

import { panelUserId } from "../_auth";

export async function GET(req: Request) {
  const auth = await panelUserId(req);
  if (auth instanceof NextResponse) return auth;
  const db = await getMongoDb();
  type HistDoc = { _id: string; messages?: unknown[] };
  const cur = db
    .collection<HistDoc>(chatHistoryColl())
    .find({}, { projection: { _id: 1, messages: 1 } })
    .sort({ _id: 1 })
    .limit(120);
  const rows = await cur.toArray();
  return NextResponse.json({
    chats: rows.map((r) => {
      const msgs = Array.isArray(r.messages) ? r.messages : [];
      const last = msgs[msgs.length - 1] as { role?: string; content?: string } | undefined;
      const preview = (last?.content ?? "").slice(0, 120);
      return { key: String(r._id), message_count: msgs.length, preview };
    }),
  });
}
