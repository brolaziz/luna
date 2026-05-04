/** Bot bilan bir xil: ADMIN_ID / ADMIN_USER_ID va vergul bilan ADMIN_IDS */

export function parseAdminIds(): Set<number> {
  const s = new Set<number>();
  const add = (raw: string | undefined) => {
    const t = (raw ?? "").trim();
    if (t && /^-?\d+$/.test(t)) s.add(parseInt(t, 10));
  };
  add(process.env.ADMIN_ID);
  add(process.env.ADMIN_USER_ID);
  for (const p of (process.env.ADMIN_IDS ?? "").split(",")) add(p);
  return s;
}

export function requireAdminIds(): Set<number> {
  const s = parseAdminIds();
  if (s.size === 0) {
    throw new Error("ADMIN_ID yoki ADMIN_IDS sozlanmagan");
  }
  return s;
}
