import { NextResponse } from "next/server";

import { requireAdminIds } from "@/lib/admin-ids";
import { bearerToken, verifySessionToken } from "@/lib/session";

export async function panelUserId(req: Request): Promise<number | NextResponse> {
  const raw = bearerToken(req);
  if (!raw) {
    return NextResponse.json({ error: "Authorization: Bearer kerak" }, { status: 401 });
  }
  try {
    const uid = await verifySessionToken(raw);
    const admins = requireAdminIds();
    if (!admins.has(uid)) {
      return NextResponse.json({ error: "Admin emassiz" }, { status: 403 });
    }
    return uid;
  } catch {
    return NextResponse.json({ error: "Sessiya yaroqsiz" }, { status: 401 });
  }
}
