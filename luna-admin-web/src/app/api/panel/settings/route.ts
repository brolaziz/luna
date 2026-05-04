import { NextResponse } from "next/server";

import { appSettingsColl } from "@/lib/collections";
import { getMongoDb } from "@/lib/mongo";

import { panelUserId } from "../_auth";

const singleton = { _id: "singleton" as const };

export async function GET(req: Request) {
  const uid = await panelUserId(req);
  if (uid instanceof NextResponse) return uid;
  const db = await getMongoDb();
  type AppDoc = {
    _id: string;
    bot_display_name?: string;
    short_bio?: string;
    language?: string;
    response_style?: string;
  };
  const doc = await db.collection<AppDoc>(appSettingsColl()).findOne(singleton);
  return NextResponse.json({
    bot_display_name: doc?.bot_display_name ?? "",
    short_bio: doc?.short_bio ?? "",
    language: doc?.language ?? "uz",
    response_style: doc?.response_style ?? "balanced",
  });
}

type PutBody = {
  bot_display_name?: string;
  short_bio?: string;
  language?: string;
  response_style?: string;
};

export async function PUT(req: Request) {
  const uid = await panelUserId(req);
  if (uid instanceof NextResponse) return uid;
  let body: PutBody;
  try {
    body = (await req.json()) as PutBody;
  } catch {
    return NextResponse.json({ error: "JSON" }, { status: 400 });
  }
  const style = (body.response_style ?? "balanced").toLowerCase();
  if (!["short", "balanced", "verbose"].includes(style)) {
    return NextResponse.json({ error: "response_style" }, { status: 400 });
  }
  const db = await getMongoDb();
  type AppDoc = {
    _id: string;
    bot_display_name?: string;
    short_bio?: string;
    language?: string;
    response_style?: string;
    updated_at?: Date;
    updated_by_tg?: number;
  };
  await db.collection<AppDoc>(appSettingsColl()).updateOne(
    singleton,
    {
      $set: {
        bot_display_name: String(body.bot_display_name ?? "").slice(0, 120),
        short_bio: String(body.short_bio ?? "").slice(0, 2000),
        language: String(body.language ?? "uz").slice(0, 40),
        response_style: style,
        updated_at: new Date(),
        updated_by_tg: uid,
      },
    },
    { upsert: true },
  );
  return NextResponse.json({ ok: true });
}
