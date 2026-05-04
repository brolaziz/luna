import crypto from "crypto";

export type TgWebAppUser = { id: number; first_name?: string; username?: string };

/** https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app */
export function validateTelegramWebAppInitData(
  initData: string,
  botToken: string,
  maxAgeSec = 86400,
): { ok: true; user: TgWebAppUser } | { ok: false; error: string } {
  try {
    const params = new URLSearchParams(initData);
    const hash = params.get("hash");
    if (!hash) return { ok: false, error: "hash yo'q" };
    const authDate = params.get("auth_date");
    if (!authDate) return { ok: false, error: "auth_date yo'q" };
    const ts = parseInt(authDate, 10);
    if (!Number.isFinite(ts) || Date.now() / 1000 - ts > maxAgeSec) {
      return { ok: false, error: "initData eskirgan" };
    }

    const pairs: [string, string][] = [];
    for (const [k, v] of params.entries()) {
      if (k === "hash") continue;
      pairs.push([k, v]);
    }
    pairs.sort((a, b) => a[0].localeCompare(b[0]));
    const dataCheckString = pairs.map(([k, v]) => `${k}=${v}`).join("\n");

    const secretKey = crypto
      .createHmac("sha256", "WebAppData")
      .update(botToken)
      .digest();
    const h = crypto
      .createHmac("sha256", secretKey)
      .update(dataCheckString)
      .digest("hex");
    if (h !== hash) return { ok: false, error: "imzo mos emas" };

    const userStr = params.get("user");
    if (!userStr) return { ok: false, error: "user yo'q" };
    const user = JSON.parse(userStr) as TgWebAppUser;
    if (!user?.id) return { ok: false, error: "user id yo'q" };
    return { ok: true, user };
  } catch (e) {
    return { ok: false, error: String(e) };
  }
}
