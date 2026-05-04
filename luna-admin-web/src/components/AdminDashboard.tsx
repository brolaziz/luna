"use client";

import {
  Activity,
  Bot,
  Brain,
  Layers,
  Loader2,
  Users,
  Zap,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { cn } from "@/lib/cn";

type Section =
  | "status"
  | "settings"
  | "groups"
  | "memory"
  | "activity"
  | "features";

type StatusPayload = {
  luna: {
    is_active: boolean;
    active_until: string | null;
    working_hours_open: boolean;
  };
  bot_process: { online: boolean; last_seen_utc: string | null };
  server_time_utc: string;
};

type GroupRow = {
  chat_id: number;
  admin_only_replies: boolean;
  note: string;
  allowed_at: string | null;
};

type MemRow = { key: string; message_count: number; preview: string };

declare global {
  interface Window {
    Telegram?: {
      WebApp?: {
        ready: () => void;
        expand: () => void;
        initData: string;
        initDataUnsafe?: { user?: { id: number; first_name?: string } };
      };
    };
  }
}

const nav: { id: Section; label: string; icon: typeof Bot }[] = [
  { id: "status", label: "Holat", icon: Activity },
  { id: "settings", label: "Bot sozlamalari", icon: Bot },
  { id: "groups", label: "Guruhlar", icon: Users },
  { id: "memory", label: "Xotira", icon: Brain },
  { id: "activity", label: "Faollik", icon: Zap },
  { id: "features", label: "Xususiyatlar", icon: Layers },
];

function Card({
  title,
  children,
  className,
}: {
  title: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section
      className={cn(
        "rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm shadow-slate-200/40",
        className,
      )}
    >
      <h2 className="text-sm font-semibold tracking-tight text-slate-800">
        {title}
      </h2>
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Btn({
  children,
  onClick,
  variant = "primary",
  disabled,
}: {
  children: React.ReactNode;
  onClick?: () => void;
  variant?: "primary" | "secondary" | "danger";
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className={cn(
        "inline-flex items-center justify-center rounded-xl px-4 py-2.5 text-sm font-medium transition",
        variant === "primary" &&
          "bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-50",
        variant === "secondary" &&
          "border border-slate-200 bg-white text-slate-800 hover:bg-slate-50",
        variant === "danger" &&
          "bg-rose-600 text-white hover:bg-rose-700 disabled:opacity-50",
      )}
    >
      {children}
    </button>
  );
}

export function AdminDashboard() {
  const [section, setSection] = useState<Section>("status");
  const [token, setToken] = useState<string | null>(null);
  const [authErr, setAuthErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [status, setStatus] = useState<StatusPayload | null>(null);
  const [settings, setSettings] = useState({
    bot_display_name: "",
    short_bio: "",
    language: "uz",
    response_style: "balanced",
  });
  const [features, setFeatures] = useState({
    reactions: true,
    group_context_tools: true,
    admin_intent_voice: true,
  });
  const [groups, setGroups] = useState<GroupRow[]>([]);
  const [memory, setMemory] = useState<MemRow[]>([]);

  const api = useCallback(
    async (path: string, init?: RequestInit) => {
      if (!token) throw new Error("sessiya");
      const r = await fetch(path, {
        ...init,
        headers: {
          ...init?.headers,
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || r.statusText);
      return j;
    },
    [token],
  );

  useEffect(() => {
    const tg = window.Telegram?.WebApp;
    if (tg) {
      tg.ready();
      tg.expand();
    }
    const initData = tg?.initData ?? "";
    if (!initData) {
      setAuthErr(
        "Telegram WebApp initData topilmadi. Panelni faqat botdagi «Web panel» tugmasi orqali oching.",
      );
      return;
    }
    (async () => {
      try {
        const r = await fetch("/api/auth", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ initData }),
        });
        const j = await r.json();
        if (!r.ok) throw new Error(j.error || "auth");
        setToken(j.token as string);
        setAuthErr(null);
      } catch (e) {
        setAuthErr(String(e));
      }
    })();
  }, []);

  const loadStatus = useCallback(async () => {
    if (!token) return;
    try {
      const j = (await api("/api/panel/status")) as StatusPayload;
      setStatus(j);
    } catch {
      /* ignore poll errors */
    }
  }, [api, token]);

  useEffect(() => {
    if (!token) return;
    loadStatus();
    const t = setInterval(loadStatus, 4000);
    return () => clearInterval(t);
  }, [token, loadStatus]);

  const loadRest = useCallback(async () => {
    if (!token) return;
    try {
      const [s, f, g, m] = await Promise.all([
        api("/api/panel/settings") as Promise<typeof settings>,
        api("/api/panel/features") as Promise<typeof features>,
        api("/api/panel/groups") as Promise<{ groups: GroupRow[] }>,
        api("/api/panel/memory") as Promise<{ chats: MemRow[] }>,
      ]);
      setSettings(s);
      setFeatures(f);
      setGroups(g.groups);
      setMemory(m.chats);
    } catch (e) {
      console.warn("panel load", e);
    }
  }, [api, token]);

  useEffect(() => {
    if (!token) return;
    loadRest();
  }, [token, loadRest, section]);

  async function saveSettings() {
    setBusy(true);
    try {
      await api("/api/panel/settings", {
        method: "PUT",
        body: JSON.stringify(settings),
      });
    } finally {
      setBusy(false);
    }
  }

  async function saveFeatures() {
    setBusy(true);
    try {
      await api("/api/panel/features", {
        method: "PUT",
        body: JSON.stringify(features),
      });
    } finally {
      setBusy(false);
    }
  }

  async function postActivity(body: object) {
    setBusy(true);
    try {
      await api("/api/panel/activity", { method: "POST", body: JSON.stringify(body) });
      await loadStatus();
    } finally {
      setBusy(false);
    }
  }

  if (authErr && !token) {
    return (
      <div className="min-h-screen bg-[#fafafa] px-4 py-16 text-center text-slate-600">
        <p className="mx-auto max-w-md text-sm leading-relaxed">{authErr}</p>
      </div>
    );
  }

  if (!token) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#fafafa]">
        <Loader2 className="h-8 w-8 animate-spin text-slate-400" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#fafafa] text-slate-900">
      <header className="sticky top-0 z-10 border-b border-slate-200/80 bg-white/90 px-4 py-4 backdrop-blur-md">
        <div className="mx-auto flex max-w-5xl flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-lg font-semibold tracking-tight">Luna</h1>
            <p className="text-xs text-slate-500">Boshqaruv paneli</p>
          </div>
          <nav className="flex flex-wrap gap-1.5">
            {nav.map((n) => {
              const Icon = n.icon;
              const active = section === n.id;
              return (
                <button
                  key={n.id}
                  type="button"
                  onClick={() => setSection(n.id)}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition",
                    active
                      ? "bg-slate-900 text-white"
                      : "bg-slate-100 text-slate-600 hover:bg-slate-200",
                  )}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {n.label}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-5xl space-y-6 px-4 py-8">
        {section === "status" && (
          <Card title="Holat (real-time)">
            {!status ? (
              <Loader2 className="h-6 w-6 animate-spin text-slate-400" />
            ) : (
              <ul className="space-y-3 text-sm">
                <li className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-slate-600">Jarayon (polling)</span>
                  <span
                    className={cn(
                      "rounded-full px-2.5 py-0.5 text-xs font-medium",
                      status.bot_process.online
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-amber-100 text-amber-900",
                    )}
                  >
                    {status.bot_process.online ? "online" : "offline / noaniq"}
                  </span>
                </li>
                <li className="flex flex-wrap justify-between gap-2 text-slate-600">
                  <span>{"So'nggi heartbeat (UTC)"}</span>
                  <span className="font-mono text-xs text-slate-800">
                    {status.bot_process.last_seen_utc ?? "—"}
                  </span>
                </li>
                <li className="flex flex-wrap justify-between gap-2 text-slate-600">
                  <span>Global ish vaqti ochiq</span>
                  <span className="font-medium text-slate-800">
                    {status.luna.working_hours_open ? "ha" : "yo\u2019q"}
                  </span>
                </li>
                <li className="flex flex-wrap justify-between gap-2 text-slate-600">
                  <span>is_active</span>
                  <span>{status.luna.is_active ? "true" : "false"}</span>
                </li>
                <li className="flex flex-wrap justify-between gap-2 text-slate-600">
                  <span>active_until</span>
                  <span className="max-w-[220px] truncate font-mono text-xs">
                    {status.luna.active_until ?? "—"}
                  </span>
                </li>
              </ul>
            )}
          </Card>
        )}

        {section === "settings" && (
          <Card title="Bot sozlamalari (MongoDB)">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block text-xs font-medium text-slate-600">
                {"Ko'rsatma nomi"}
                <input
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  value={settings.bot_display_name}
                  onChange={(e) =>
                    setSettings((s) => ({ ...s, bot_display_name: e.target.value }))
                  }
                />
              </label>
              <label className="block text-xs font-medium text-slate-600">
                Til kodi
                <input
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  value={settings.language}
                  onChange={(e) =>
                    setSettings((s) => ({ ...s, language: e.target.value }))
                  }
                />
              </label>
              <label className="sm:col-span-2 block text-xs font-medium text-slate-600">
                Qisqa tavsif
                <textarea
                  className="mt-1 min-h-[88px] w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  value={settings.short_bio}
                  onChange={(e) =>
                    setSettings((s) => ({ ...s, short_bio: e.target.value }))
                  }
                />
              </label>
              <label className="sm:col-span-2 block text-xs font-medium text-slate-600">
                Javob uslubi
                <select
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  value={settings.response_style}
                  onChange={(e) =>
                    setSettings((s) => ({ ...s, response_style: e.target.value }))
                  }
                >
                  <option value="short">Qisqa</option>
                  <option value="balanced">Muvozanat</option>
                  <option value="verbose">Batafsilroq</option>
                </select>
              </label>
            </div>
            <div className="mt-4 flex gap-2">
              <Btn onClick={() => saveSettings()} disabled={busy}>
                Saqlash
              </Btn>
            </div>
          </Card>
        )}

        {section === "groups" && (
          <Card title="Guruhlar">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[520px] text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="pb-2 pr-2">ID</th>
                    <th className="pb-2 pr-2">Faqat admin javobi</th>
                    <th className="pb-2 pr-2">Eslatma</th>
                    <th className="pb-2" />
                  </tr>
                </thead>
                <tbody>
                  {groups.map((g) => (
                    <tr key={g.chat_id} className="border-b border-slate-100 align-top">
                      <td className="py-2 pr-2 font-mono">{g.chat_id}</td>
                      <td className="py-2 pr-2">
                        <button
                          type="button"
                          className="text-sky-700 underline"
                          onClick={async () => {
                            await api(`/api/panel/groups/${g.chat_id}`, {
                              method: "PATCH",
                              body: JSON.stringify({
                                admin_only_replies: !g.admin_only_replies,
                              }),
                            });
                            await loadRest();
                          }}
                        >
                          {g.admin_only_replies ? "ha" : "yo\u2019q"}
                        </button>
                      </td>
                      <td className="py-2 pr-2">
                        <input
                          className="w-full min-w-[120px] rounded-lg border border-slate-200 px-2 py-1"
                          defaultValue={g.note}
                          onBlur={async (e) => {
                            await api(`/api/panel/groups/${g.chat_id}`, {
                              method: "PATCH",
                              body: JSON.stringify({ note: e.target.value }),
                            });
                          }}
                        />
                      </td>
                      <td className="py-2">
                        <button
                          type="button"
                          className="text-rose-600 text-xs underline"
                          onClick={async () => {
                            if (!confirm("Guruhni whitelistdan olib tashlash?")) return;
                            await api(`/api/panel/groups/${g.chat_id}`, {
                              method: "DELETE",
                            });
                            await loadRest();
                          }}
                        >
                          Olib tashlash
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {groups.length === 0 && (
                <p className="text-sm text-slate-500">{"Hozircha guruh yo'q."}</p>
              )}
            </div>
          </Card>
        )}

        {section === "memory" && (
          <Card title="Suhbat xotiralari (chat_history)">
            <ul className="space-y-2 text-sm">
              {memory.map((m) => (
                <li
                  key={m.key}
                  className="flex flex-col gap-1 rounded-xl border border-slate-100 bg-slate-50/50 p-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div>
                    <div className="font-mono text-xs text-slate-800">{m.key}</div>
                    <div className="text-xs text-slate-500">
                      {m.message_count} xabar — {m.preview || "—"}
                    </div>
                  </div>
                  <Btn
                    variant="danger"
                    onClick={async () => {
                      if (!confirm("Bu chat xotirasini o\u2019chirish?")) return;
                      await api("/api/panel/memory/delete", {
                        method: "POST",
                        body: JSON.stringify({ key: m.key }),
                      });
                      await loadRest();
                    }}
                  >
                    {"O\u2019chirish"}
                  </Btn>
                </li>
              ))}
            </ul>
            {memory.length === 0 && (
              <p className="text-sm text-slate-500">{"Yozuvlar yo'q."}</p>
            )}
          </Card>
        )}

        {section === "activity" && (
          <Card title="Global faollik">
            <p className="mb-4 text-xs text-slate-500">
              Botdagi «Faollik» tugmalari bilan bir xil Mongo holat.
            </p>
            <div className="flex flex-wrap gap-2">
              <Btn onClick={() => postActivity({ action: "open" })} disabled={busy}>
                Cheksiz faol
              </Btn>
              <Btn
                variant="secondary"
                onClick={() => postActivity({ action: "off" })}
                disabled={busy}
              >
                Nofaol
              </Btn>
              <Btn
                variant="secondary"
                onClick={() => postActivity({ action: "until", hhmm: "1800" })}
                disabled={busy}
              >
                18:00 gacha
              </Btn>
              <Btn
                variant="secondary"
                onClick={() => postActivity({ action: "until", hhmm: "2100" })}
                disabled={busy}
              >
                21:00 gacha
              </Btn>
            </div>
          </Card>
        )}

        {section === "features" && (
          <Card title="Xususiyatlar (panelda saqlanadi)">
            <p className="mb-4 text-xs text-slate-500">
              Hozircha UI va reja uchun; bot modullariga bosqichma-bosqich ulash mumkin.
            </p>
            {(
              [
                ["reactions", "Reaksiyalar (LLM)"] as const,
                ["group_context_tools", "Guruh konteksti / vositalar"] as const,
                ["admin_intent_voice", "Admin matn intentlari"] as const,
              ] as const
            ).map(([key, label]) => (
              <label
                key={key}
                className="mb-3 flex cursor-pointer items-center justify-between gap-4 rounded-xl border border-slate-100 px-3 py-2"
              >
                <span className="text-sm">{label}</span>
                <input
                  type="checkbox"
                  className="h-4 w-4 accent-slate-900"
                  checked={features[key]}
                  onChange={(e) =>
                    setFeatures((f) => ({ ...f, [key]: e.target.checked }))
                  }
                />
              </label>
            ))}
            <Btn onClick={() => saveFeatures()} disabled={busy}>
              Saqlash
            </Btn>
          </Card>
        )}
      </main>
    </div>
  );
}
