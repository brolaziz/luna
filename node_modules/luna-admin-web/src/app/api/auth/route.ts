import { NextResponse } from "next/server";

import { requireAdminIds } from "@/lib/admin-ids";
import { signSession } from "@/lib/session";
import { validateTelegramWebAppInitData } from "@/lib/telegram-webapp";

export async function POST(req: Request) {
  try {
    const body = (await req.json()) as { initData?: string };
    const initData = (body.initData ?? "").trim();
    const token = (process.env.BOT_TOKEN ?? "").trim();
    if (!token) {
      return NextResponse.json({ error: "BOT_TOKEN sozlanmagan" }, { status: 500 });
    }
    if (!initData) {
      return NextResponse.json({ error: "initData kerak" }, { status: 400 });
    }
    const v = validateTelegramWebAppInitData(initData, token);
    if (!v.ok) {
      return NextResponse.json({ error: v.error }, { status: 401 });
    }
    const admins = requireAdminIds();
    if (!admins.has(v.user.id)) {
      return NextResponse.json({ error: "Faqat admin" }, { status: 403 });
    }
    const jwt = await signSession(v.user.id);
    return NextResponse.json({
      token: jwt,
      user: { id: v.user.id, first_name: v.user.first_name, username: v.user.username },
    });
  } catch (e) {
    return NextResponse.json({ error: String(e) }, { status: 500 });
  }
}
