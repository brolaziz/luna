import { NextResponse } from "next/server";

import { groupsColl } from "@/lib/collections";
import { getMongoDb } from "@/lib/mongo";

import { panelUserId } from "../_auth";

export async function GET(req: Request) {
  const auth = await panelUserId(req);
  if (auth instanceof NextResponse) return auth;
  const db = await getMongoDb();
  type GroupDoc = {
    _id: number;
    allowed_at?: Date;
    allowed_by?: number;
    admin_only_replies?: boolean;
    note?: string;
  };
  const rows = await db
    .collection<GroupDoc>(groupsColl())
    .find({})
    .sort({ _id: 1 })
    .limit(500)
    .toArray();
  return NextResponse.json({
    groups: rows.map((r) => ({
      chat_id: r._id,
      allowed_at: r.allowed_at ?? null,
      allowed_by: r.allowed_by ?? null,
      admin_only_replies: !!r.admin_only_replies,
      note: r.note ?? "",
    })),
  });
}
