import { SignJWT, jwtVerify } from "jose";

const ISS = "luna-admin-web";

function secretKey() {
  const s = (process.env.WEBAPP_JWT_SECRET ?? "").trim();
  if (!s || s.length < 16) {
    throw new Error("WEBAPP_JWT_SECRET kamida 16 belgi bo'lsin");
  }
  return new TextEncoder().encode(s);
}

export async function signSession(userId: number): Promise<string> {
  return new SignJWT({ v: 1 })
    .setProtectedHeader({ alg: "HS256" })
    .setSubject(String(userId))
    .setIssuer(ISS)
    .setIssuedAt()
    .setExpirationTime("12h")
    .sign(secretKey());
}

export async function verifySessionToken(token: string): Promise<number> {
  const { payload } = await jwtVerify(token, secretKey(), { issuer: ISS });
  const sub = payload.sub;
  if (!sub || !/^-?\d+$/.test(sub)) throw new Error("sub");
  return parseInt(sub, 10);
}

export function bearerToken(req: Request): string | null {
  const h = req.headers.get("authorization");
  if (!h?.toLowerCase().startsWith("bearer ")) return null;
  return h.slice(7).trim() || null;
}
