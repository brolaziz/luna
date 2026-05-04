import { NextResponse } from "next/server";

import { appSettingsColl } from "@/lib/collections";
import { getMongoDb } from "@/lib/mongo";

import { panelUserId } from "../_auth";

const singleton = { _id: "singleton" as const };

export async function GET(req: Request) {
  const uid = await panelUserId(req);
  if (uid instanceof NextResponse) return uid;
  const db = await getMongoDb();
  type AppDoc = { _id: string; features?: Record<string, boolean> };
  const doc = await db.collection<AppDoc>(appSettingsColl()).findOne(singleton);
  const f = doc?.features ?? {};
  return NextResponse.json({
    reactions: f.reactions !== false,
    group_context_tools: f.group_context_tools !== false,
    admin_intent_voice: f.admin_intent_voice !== false,
  });
}

type PutBody = {
  reactions?: boolean;
  group_context_tools?: boolean;
  admin_intent_voice?: boolean;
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
  const db = await getMongoDb();
  type AppDoc = {
    _id: string;
    features?: Record<string, boolean>;
    features_updated_at?: Date;
    features_updated_by_tg?: number;
  };
  const cur: AppDoc =
    (await db.collection<AppDoc>(appSettingsColl()).findOne(singleton)) ??
    ({ _id: "singleton" } as AppDoc);
  const prev = (cur.features ?? {}) as Record<string, boolean>;
  const features = {
    reactions: body.reactions ?? prev.reactions ?? true,
    group_context_tools: body.group_context_tools ?? prev.group_context_tools ?? true,
    admin_intent_voice: body.admin_intent_voice ?? prev.admin_intent_voice ?? true,
  };
  await db.collection<AppDoc>(appSettingsColl()).updateOne(
    singleton,
    {
      $set: {
        features,
        features_updated_at: new Date(),
        features_updated_by_tg: uid,
      },
    },
    { upsert: true },
  );
  return NextResponse.json({ ok: true, features });
}
