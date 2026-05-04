import { fromZonedTime, toZonedTime } from "date-fns-tz";

/** Python `schedule_preset_until` bilan bir xil mantiq */
export function schedulePresetUntil(
  hh: number,
  mm: number,
  timeZone: string,
): Date | null {
  if (hh < 0 || hh > 23 || mm < 0 || mm > 59) return null;
  const now = new Date();
  const z = toZonedTime(now, timeZone);
  const y = z.getFullYear();
  const mo = z.getMonth();
  const d = z.getDate();
  const targetLocal = new Date(y, mo, d, hh, mm, 0, 0);
  let utc = fromZonedTime(targetLocal, timeZone);
  if (utc.getTime() <= now.getTime()) {
    const tomorrow = new Date(y, mo, d + 1, hh, mm, 0, 0);
    utc = fromZonedTime(tomorrow, timeZone);
  }
  return utc;
}
