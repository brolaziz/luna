import { NextResponse } from "next/server";

import { groupsColl } from "@/lib/collections";
import { getMongoDb } from "@/lib/mongo";

import { panelUserId } from "../../_auth";

type Ctx = { params: Promise<{ chatId: string }> };

export async function PATCH(req: Request, ctx: Ctx) {
  const uid = await panelUserId(req);
  if (uid instanceof NextResponse) return uid;
  const { chatId: raw } = await ctx.params;
  const chatId = parseInt(raw, 10);
  if (!Number.isFinite(chatId)) {
    return NextResponse.json({ error: "chatId" }, { status: 400 });
  }
  let body: { admin_only_replies?: boolean; note?: string };
  try {
    body = (await req.json()) as typeof body;
  } catch {
    return NextResponse.json({ error: "JSON" }, { status: 400 });
  }
  const db = await getMongoDb();
  type GroupDoc = { _id: number; admin_only_replies?: boolean; note?: string };
  const coll = db.collection<GroupDoc>(groupsColl());
  const set: Record<string, unknown> = {};
  if (typeof body.admin_only_replies === "boolean") {
    set.admin_only_replies = body.admin_only_replies;
  }
  if (typeof body.note === "string") {
    set.note = body.note.slice(0, 2000);
  }
  if (Object.keys(set).length === 0) {
    return NextResponse.json({ error: "maydon yo'q" }, { status: 400 });
  }
  const res = await coll.updateOne({ _id: chatId }, { $set: set });
  if (!res.matchedCount) {
    return NextResponse.json({ error: "guruh topilmadi" }, { status: 404 });
  }
  return NextResponse.json({ ok: true });
}

export async function DELETE(req: Request, ctx: Ctx) {
  const uid = await panelUserId(req);
  if (uid instanceof NextResponse) return uid;
  const { chatId: raw } = await ctx.params;
  const chatId = parseInt(raw, 10);
  if (!Number.isFinite(chatId)) {
    return NextResponse.json({ error: "chatId" }, { status: 400 });
  }
  const db = await getMongoDb();
  type GroupDoc = { _id: number };
  await db.collection<GroupDoc>(groupsColl()).deleteOne({ _id: chatId });
  return NextResponse.json({ ok: true });
}
