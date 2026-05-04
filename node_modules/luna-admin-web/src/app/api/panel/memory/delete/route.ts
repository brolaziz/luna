import { NextResponse } from "next/server";

import { chatHistoryColl } from "@/lib/collections";
import { getMongoDb } from "@/lib/mongo";

import { panelUserId } from "../../_auth";

export async function POST(req: Request) {
  const uid = await panelUserId(req);
  if (uid instanceof NextResponse) return uid;
  let body: { key?: string };
  try {
    body = (await req.json()) as { key?: string };
  } catch {
    return NextResponse.json({ error: "JSON" }, { status: 400 });
  }
  const key = (body.key ?? "").trim();
  if (!key || key.length > 200) {
    return NextResponse.json({ error: "key" }, { status: 400 });
  }
  const db = await getMongoDb();
  await db.collection<{ _id: string }>(chatHistoryColl()).deleteOne({ _id: key });
  return NextResponse.json({ ok: true });
}
