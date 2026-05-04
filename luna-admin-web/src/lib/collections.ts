export function stateColl() {
  return (process.env.MONGO_STATE_COLLECTION ?? "luna_state").trim() || "luna_state";
}
export function groupsColl() {
  return (
    process.env.MONGO_ALLOWED_GROUPS_COLLECTION ?? "allowed_groups"
  ).trim() || "allowed_groups";
}
export function chatHistoryColl() {
  return (
    process.env.MONGO_CHAT_HISTORY_COLLECTION ?? "chat_history"
  ).trim() || "chat_history";
}
export function appSettingsColl() {
  return (
    process.env.MONGO_APP_SETTINGS_COLLECTION ?? "luna_app_settings"
  ).trim() || "luna_app_settings";
}
export function botMetaColl() {
  return (process.env.MONGO_BOT_META_COLLECTION ?? "luna_bot_meta").trim() || "luna_bot_meta";
}
