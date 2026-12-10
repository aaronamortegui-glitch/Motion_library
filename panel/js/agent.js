// Motion DNA panel — Agent section. Type an order; the panel runs Claude Code in the background (Node.js in CEP) with the
// Motion DNA MCP server and the context of the open comp. Claude follows CLAUDE.md, drives After Effects through the
// bridge, and its steps and answer stream back here. After Effects stays responsive.
//   Chat     the conversation. Safe mode: only the Motion DNA tools. Full mode: also Figma, files and scripts (never
//            git commit or push). Review notes come back as rule proposals: keep them in the brand, the project or the
//            general rules (CONTRIBUTING §9) with one click.
//   Library  the Styles, Techniques and Kit: what each one does, with a ready order to send or copy (for Claude Code too).
//   Project  a folder per piece (motion-dna.project.json + CLAUDE.md + .mcp.json): Claude works there, with its brand,
//            and keeps ONE conversation per project that also opens in the Claude app or a terminal (claude --resume).
// One-time setup: Connect Claude (one button, a sign-in window), and optionally Figma.
"use strict";

const AG = {
  node: null, exe: null, ready: false, logged: null, method: "", proc: null, session: store.get("agentSession", null),
  mode: store.get("agentMode", "safe"), ctx: store.get("agentCtx", { brand: true, comp: true, selection: true }),
  log: store.get("agentLog", []),   // [{role: "you"|"agent"|"step"|"done"|"error"|"rule", text, rule?, state?}]
  tab: store.get("agentTab", "chat"), libKind: store.get("agentLib", "styles"), libSel: null, libQ: "",
  costSeen: store.get("agentCost", {}),   // total_cost_usd is cumulative per conversation: remember the last total
};
let PJ = null;   // the open project: {dir, p} (p = motion-dna.project.json)
const nodeReq = () => window.require || (window.cep_node && window.cep_node.require) || null;
// A new project gets two structures (host.jsx mdna_project_new): folders on disk, paired with the project's Drive folder
// so every creative finds files in the same place, and bins inside the After Effects project. Each entry: [name, what
// goes in it]; the descriptions go into the project's CLAUDE.md so the agent files things the same way.
const PROJECT_FOLDERS = [
  ["01_Brief", "the brief and client inputs"],
  ["02_Reference", "references and moodboards"],
  ["03_Static_Assets", "stills, images, logos and design files (Figma exports)"],
  ["04_Footage", "video footage and AI clips"],
  ["05_Audio", "music, voice-over and sound effects"],
  ["06_AE_Files", "the After Effects project (.aep), one file per version"],
  ["07_Renders", "renders and exports"],
  ["08_Claude", "this project's conversation with the agent: agent-chat.md, sessions/, attachments/, usage.csv"],
  ["09_AE_Collect", "File › Dependencies › Collect Files, for handing the project to someone else"],
];
const AE_BINS = [
  ["01_Static_Assets", "imported stills, images, logos and design files"],
  ["02_Footage", "imported video"],
  ["03_Audio", "imported music, voice-over and sound effects"],
  ["04_Precomps", "precomps"],
  ["05_Master_Comps", "the comps that are delivered and rendered"],
];
// A project's Claude folder, where its conversation is kept: 08_Claude in new projects, Claude in older ones (and in a
// brand's own folder). Found by name, so a renumbered list still finds it.
function claudeDir(dir) {
  const fs = nodeReq()("fs"), path = nodeReq()("path");
  try { const hit = fs.readdirSync(dir).find((n) => /^(\d+_)?claude$/i.test(n) && fs.statSync(path.join(dir, n)).isDirectory()); if (hit) return path.join(dir, hit); } catch (e) {}
  return path.join(dir, "Claude");
}

// macOS apps start with a bare PATH (/usr/bin:/bin…): add Homebrew, ~/.local/bin and npm's folder so claude, codex,
// node, git and python3 resolve the same way they do in a terminal
(function macPath() {
  try {
    if (typeof process === "undefined" || process.platform !== "darwin") return;
    const home = nodeReq()("os").homedir(), have = (process.env.PATH || "").split(":");
    let nvm = [];   // npm installs under nvm: the newest node's bin
    try { const d = home + "/.nvm/versions/node"; nvm = nodeReq()("fs").readdirSync(d).sort((a, b) => b.localeCompare(a, undefined, { numeric: true })).slice(0, 1).map((v) => d + "/" + v + "/bin"); } catch (e) {}
    const add = ["/opt/homebrew/bin", "/usr/local/bin", home + "/.local/bin", home + "/.npm-global/bin", home + "/.volta/bin"].concat(nvm).filter((d) => have.indexOf(d) < 0);
    process.env.PATH = add.concat(have).filter(Boolean).join(":");
  } catch (e) {}
})();
// a command in a new Terminal window (macOS): a .command file opened with `open` needs no permission to control
// Terminal (AppleScript would, and fails silently when it is denied)
function macTerminal(cmd) {
  const req = nodeReq(), fs = req("fs"), path = req("path"), os = req("os");
  const file = path.join(os.tmpdir(), "motion-dna-" + Date.now() + ".command");
  try {
    fs.writeFileSync(file, "#!/bin/zsh\nexport PATH=" + JSON.stringify(process.env.PATH || "") + "\n" + cmd + "\n");
    fs.chmodSync(file, 0o755);
  } catch (e) { toast("Could not open Terminal: " + e.message, true); return; }
  req("child_process").execFile("open", ["-a", "Terminal", file], (err) => { if (err) toast("Could not open Terminal: " + err.message, true); });
}
// the newest Claude Code shipped with the desktop app (its folder changes with every update), else `claude` on PATH
function findClaude() {
  const req = nodeReq(); if (!req) return null;
  const fs = req("fs"), path = req("path"), os = req("os");
  // the Windows Store build of the desktop app keeps its files in a private folder (AppData\Local\Packages\Claude_*
  // LocalCache\Roaming): other programs, like After Effects, only see them there
  const bases = process.platform === "darwin" ? [path.join(os.homedir(), "Library", "Application Support", "Claude", "claude-code")]
    : [path.join(process.env.APPDATA || path.join(os.homedir(), "AppData", "Roaming"), "Claude", "claude-code")];
  try {
    const pk = path.join(process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local"), "Packages");
    for (const d of fs.readdirSync(pk)) if (/^Claude_/i.test(d)) bases.push(path.join(pk, d, "LocalCache", "Roaming", "Claude", "claude-code"));
  } catch (e) {}
  try {   // newer desktop builds keep it in AppData\Local\Claude-Data\claude_<id>\claude-code
    const cd = path.join(process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local"), "Claude-Data");
    for (const d of fs.readdirSync(cd)) if (/^claude_/i.test(d)) bases.push(path.join(cd, d, "claude-code"));
  } catch (e) {}
  const cands = [];
  for (const base of bases) {
    try {
      for (const v of fs.readdirSync(base)) for (const h of fs.readdirSync(path.join(base, v))) {
        const exe = path.join(base, v, h, process.platform === "win32" ? "claude.exe" : "claude");
        if (fs.existsSync(exe)) cands.push({ v, exe });
      }
    } catch (e) {}
  }
  const ver = (s) => s.split(".").map((n) => +n || 0);
  cands.sort((a, b) => { const x = ver(a.v), y = ver(b.v); for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return y[i] - x[i]; return 0; });
  if (cands.length) return cands[0].exe;
  if (process.platform === "win32") { const p = path.join(os.homedir(), ".local", "bin", "claude.exe"); if (fs.existsSync(p)) return p; }   // the native installer, often not on PATH
  else for (const p of [path.join(os.homedir(), ".local", "bin", "claude"), "/opt/homebrew/bin/claude", "/usr/local/bin/claude"]) if (fs.existsSync(p)) return p;
  return "claude";
}
// The desktop app updates its Claude Code (sometimes several times a day) and deletes the older builds, so a path found
// when the panel opened can be gone hours later: "Connect Claude" then opened a terminal that said "The system cannot
// find the path specified". AG.exe is checked on every use and looked up again when its file is gone.
(function () {
  let exe = null;
  Object.defineProperty(AG, "exe", {
    get() {
      if (exe && exe !== "claude") { try { if (!nodeReq()("fs").existsSync(exe)) exe = null; } catch (e) {} }
      if (!exe && nodeReq()) exe = findClaude();
      return exe;
    },
    set(v) { exe = v; },
  });
})();
// header dots for Claude and Figma: checked when the panel opens, every 10 minutes, and after Setup's Check again
function setDot(id, state, tip) {   // state: true (ok) | false (needs action) | null (checking / unknown)
  const b = document.getElementById(id); if (!b) return;
  b.classList.toggle("on", state === true); b.classList.toggle("off", state === false); b.title = tip;
}
async function connStatus() {
  if (!IN_AE || !nodeReq()) {
    const why = IN_AE ? "Node.js is off in this panel: restart After Effects" : "only inside After Effects";
    setDot("st-claude", null, "Claude Code: " + why); setDot("st-figma", null, "Figma: " + why); return;
  }
  AG.exe = AG.exe || findClaude();
  setDot("st-claude", null, "Claude Code sign-in: checking…"); setDot("st-figma", null, "Figma: checking…");
  AG.logged = await authStatus();
  claudeDot();
  if (typeof agent.draw === "function") agent.draw();
  AG.figma = await figmaStatus();
  setDot("st-figma", AG.figma === "connected", { connected: "Figma: connected (Agent, Full mode)", auth: "Figma: added, needs sign-in. Click for the step.",
    missing: "Figma: not connected. Click to connect it.", unknown: "Figma: status unknown. Click to check." }[AG.figma]);
  if (AG.figma === "unknown") setDot("st-figma", null, "Figma: status unknown. Click to check.");
  codexDot(AG.codexSt = await codexStatus());
}
function claudeDot() {
  if (typeof codexOnly === "function" && codexOnly()) return setDot("st-claude", false, "Claude: off for this brand (client policy: Codex only)");
  setDot("st-claude", AG.logged, AG.logged ? "Claude Code: signed in (Agent ready)" : AG.logged === false ? "Claude Code: not signed in. Click to sign in." : "Claude Code: not found. Click for setup.");
}
// the active brand changed (or another project opened): a Codex-only brand stops a running order and turns the chat off
function policyChanged() {
  const on = typeof codexOnly === "function" && codexOnly();
  if (on === AG.codexOnly) return; AG.codexOnly = on;
  if (on && AG.proc) stopAgent();
  if (AG.logged !== undefined) claudeDot();
  if (agent.render) agent.render();
}
function codexDot(cx) {   // shown only where Codex is installed (it is optional): green when signed in and it has the Motion DNA tools
  const b = document.getElementById("st-codex"); if (!b) return;
  b.hidden = !(cx && cx.found); if (b.hidden) return;
  setDot("st-codex", cx.logged && cx.mcp, cx.logged && cx.mcp ? "Codex: connected (it has the Motion DNA tools)"
    : !cx.logged ? "Codex: not signed in. Click to sign in with ChatGPT." : "Codex: Motion DNA is not added yet. Click to add it.");
}
function openSetup() { if (agent.showSetup) agent.showSetup(); }
// Connectors the Agent can use, found in `claude mcp list` either from the Claude account ("claude.ai Krea"), a plugin
// ("plugin:figma:figma") or added by hand ("krea"); each one connects with a browser Allow (`claude mcp login`).
const SVC = { figma: { label: "Figma", url: "https://mcp.figma.com/mcp" }, krea: { label: "Krea", url: "https://api.krea.ai/mcp" }, flora: { label: "Flora", url: "https://agents.flora.ai/mcp" } };
let MCPLIST = null;
function mcpList(fresh) {   // claude mcp list runs a health check (a few seconds): one read serves every connector for 20 s
  if (!fresh && MCPLIST && Date.now() - MCPLIST.at < 20000) return MCPLIST.p;
  const p = new Promise((resolve) => {
    try { nodeReq()("child_process").execFile(AG.exe, ["mcp", "list"], { timeout: 45000, windowsHide: true, cwd: S.root || undefined }, (err, out) => resolve({ err, out: String(out || "") })); }
    catch (e) { resolve({ err: e, out: "" }); }
  });
  MCPLIST = { at: Date.now(), p }; return p;
}
// <pure> (tools/test_mcp_status.js runs this block on its own: keep it free of panel globals)
// The status is what follows the last " - " ("✔ Connected", "! Needs authentication", "✗ Failed to connect"): matching the whole line
// would also take "Disconnected" or a URL that happens to contain "fail" for a status.
const lineOk = (l) => /^[^A-Za-z]*connected\b/i.test(l.indexOf(" - ") < 0 ? l : l.slice(l.lastIndexOf(" - ") + 3));
const clean = (s) => String(s || "").replace(/\x1b\[[0-9;]*m/g, "");   // colour codes (FORCE_COLOR) would break the line match
// A hand-added server (`krea`) that is NOT connected, next to a connected one of the same service (from the Claude account or a
// plugin), never finishes its login and keeps asking to reconnect. Only that line qualifies: bare name, our own URL, not connected;
// a connected `figma` next to the plugin's is left alone.
function strayLine(lines, name, url) {
  const bare = new RegExp("^" + name + ":", "i");
  return lines.some(lineOk) && lines.some((l) => bare.test(l) && !lineOk(l) && l.indexOf(url) > -1);
}
// how Claude Code spells a server inside tool names: "claude.ai Krea" → claude_ai_Krea, "plugin:figma:figma" → plugin_figma_figma
const toolServer = (server) => String(server).replace(/[^A-Za-z0-9_-]/g, "_");
// what the Agent never does on a generator, whatever the server is called: account, sharing and deleting stay with the user
// (deny rules match exact tool names while the allow rule takes the whole server, so every way of writing a file or editing a
// moodboard is listed: write_files_inline / write_files_upload do what write_files does, update_moodboard what update_style does)
const GEN_DENY = ["create_api_token", "revoke_api_token", "list_api_tokens", "start_free_trial", "show_plans", "delete_moodboard", "delete_style",
  "overwrite_files", "create_style", "update_style", "write_files", "write_files_inline", "write_files_upload", "create_folders",
  "create_moodboard", "update_moodboard", "call_desktop_tool", "flora_share_project",
  "flora_remove_from_canvas", "flora_rename_project", "flora_resolve_comment_thread", "flora_update_project_sharing", "flora_train_lora", "flora_delete_comment"];
// What "Copy diagnostics" shows of `claude mcp list`: it also prints the command line and URL of every other server (which can carry
// keys or private hosts), so only the Figma / Krea / Flora lines stay in full (query strings masked); the rest is "name: (hidden) - status".
function listForDiagnostics(out) {
  const mine = new RegExp("^(claude\\.ai |plugin:[\\w-]+:)?(figma|krea|flora):", "i");
  return clean(out).split(/\r?\n/).map((l) => l.trim()).filter(Boolean).map((l) => {
    if (mine.test(l)) return l.replace(/\?\S*/g, "?***");
    const i = l.indexOf(": "), j = l.lastIndexOf(" - ");
    return i > 0 && j > i ? l.slice(0, i) + ": (hidden) - " + l.slice(j + 3) : "(line hidden)";
  }).join("\n");
}
// the home folder becomes "~" (either slash, any case: C:\Users\x or c:/users/x); bearer tokens and key-like pairs are masked
function redactSecrets(s, homedir) {
  const parts = String(homedir || "").split(/[\\/]+/).filter(Boolean).map((p) => p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const home = parts.length ? (/^[\\/]/.test(homedir) ? "[\\\\/]" : "") + parts.join("[\\\\/]") : "";   // POSIX paths start with a slash
  if (home) s = s.replace(new RegExp(home, "gi"), "~");
  return s.replace(/Bearer\s+\S+/gi, "Bearer ***").replace(/[A-Za-z0-9_-]{20,}:[A-Za-z0-9_-]{16,}/g, "***");
}
// One unconfirmed bad read (the account's connectors missing from the list) must not undo a service Setup confirmed as connected:
// it takes two in a row. → { svc: the status to keep, miss: bad reads in a row, hold: true when the connected status was kept }
function foldStatus(prev, miss, st) {
  const bad = st === "missing" || st === "auth", m = bad ? (miss || 0) + 1 : 0, hold = bad && prev === "connected" && m < 2;
  return { svc: hold ? prev : st, miss: m, hold };
}
const allowGen = (names) => names.map((g) => "mcp__" + g);
const denyGen = (names) => names.flatMap((g) => GEN_DENY.map((t) => `mcp__${g}__${t}`));
const GEN = ["claude_ai_Krea", "krea", "claude_ai_Flora", "flora"];   // generators: claude.ai connectors or servers added by hand
// The generators' own names (from `claude mcp list`, kept in `servers`) join the fixed ones, so a connector spelled differently is
// still usable; the allow list and the deny list are built from the same names: nothing is allowed without its deny rules.
function genNamesFrom(servers) {
  const set = new Set(GEN);
  for (const n of ["krea", "flora"]) if (servers && servers[n]) set.add(toolServer(servers[n]));
  return [...set];
}
// More apps for the Agent (Full mode). Google Drive and Slack come from the user's claude.ai connectors and are allowed
// tool by tool: reading, plus a Drive upload and a Slack draft (never a message sent, a share or a delete). Blender
// (Blender Lab's MCP, the one the Claude app installs) is started by the panel when it is installed.
const DRIVE_TOOLS = ["search_files", "list_recent_files", "get_file_metadata", "read_file_content", "download_file_content", "create_file"];
const SLACK_TOOLS = ["slack_search_public", "slack_search_public_and_private", "slack_search_channels", "slack_search_users", "slack_list_user_channels",
  "slack_read_channel", "slack_read_thread", "slack_read_canvas", "slack_read_file", "slack_read_user_profile", "slack_get_reactions", "slack_send_message_draft"];
const appTools = () => [...DRIVE_TOOLS.map((x) => `mcp__claude_ai_Google_Drive__${x}`),
  ...SLACK_TOOLS.map((x) => `mcp__claude_ai_Slack__${x}`), "mcp__blender"];
const fullToolsFor = (names) => ["mcp__motion-dna", "mcp__figma", "mcp__claude_ai_Figma", "mcp__plugin_figma_figma", ...allowGen(names), ...appTools(), "ToolSearch", "Read", "Write", "Edit", "Glob", "Grep", "WebFetch",
  "Bash(python:*)", "Bash(python3:*)", "Bash(bash tools/:*)", "Bash(ffmpeg:*)", "Bash(ffprobe:*)", "Bash(ls:*)", "Bash(mkdir:*)"];
const neverToolsFor = (names) => ["Bash(git commit:*)", "Bash(git push:*)", "Bash(git reset:*)", "Bash(rm -rf:*)",
  "mcp__motion-dna__add_brand_note",   // in the panel the user decides where a rule goes (the proposal card)
  ...denyGen(names)];   // tokens, plans, trials, LoRA training, shares and deletes stay with the user
// </pure>
function blenderServer() {   // { command, args } for Blender Lab's MCP via the Claude app's own uv, or null
  if (!nodeReq()) return null;
  const fs = nodeReq()("fs"), path = nodeReq()("path"), os = nodeReq()("os");
  const roots = process.platform === "win32"
    ? (() => { const l = process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local"), out = [];
        try { for (const d of fs.readdirSync(path.join(l, "Claude-Data"))) if (/^claude_/i.test(d)) out.push(path.join(l, "Claude-Data", d)); } catch (e) {}
        out.push(path.join(process.env.APPDATA || "", "Claude")); return out; })()
    : [path.join(os.homedir(), "Library", "Application Support", "Claude")];
  for (const r of roots) {
    const ext = path.join(r, "Claude Extensions", "ant.dir.gh.blender.blender-mcp");
    if (!fs.existsSync(ext)) continue;
    let uv = null;
    try { for (const d of fs.readdirSync(path.join(r, "uv-runtime"))) { const f = path.join(r, "uv-runtime", d, process.platform === "win32" ? "uv.exe" : "uv"); if (fs.existsSync(f)) uv = f; } } catch (e) {}
    if (!uv && process.platform !== "win32") uv = ["/opt/homebrew/bin/uv", "/usr/local/bin/uv", path.join(os.homedir(), ".local", "bin", "uv")].find((f) => fs.existsSync(f)) || null;
    if (uv) return { command: uv, args: ["--directory", ext, "run", "blender-mcp"] };
  }
  return null;
}
async function svcStatus(name, fresh) {   // "connected" | "auth" | "missing" | "unknown"
  const { err, out } = await mcpList(fresh);
  const re = new RegExp("^(claude\\.ai |plugin:[\\w-]+:)?" + name + ":", "i");
  const lines = clean(out).split(/\r?\n/).map((l) => l.trim()).filter((l) => re.test(l));
  AG.stray = AG.stray || {}; AG.stray[name] = false;
  if (!lines.length) return err ? "unknown" : "missing";
  const ok = lines.find(lineOk);
  AG.server = AG.server || {}; const ln = ok || lines[0]; AG.server[name] = ln.slice(0, ln.indexOf(": ")).replace(/:$/, "");   // e.g. "claude.ai Krea", "figma"
  AG.stray[name] = strayLine(lines, name, SVC[name].url);   // shown in Setup with a Remove button, never removed behind the user's back
  return ok ? "connected" : "auth";
}
// Removes the duplicate. `claude mcp get` says which scope holds it (local belongs to the folder the command runs in, so it runs
// in the Motion DNA folder); project scope is the user's own .mcp.json and is never edited.
function removeStray(name, done) {   // done(message) with a message when nothing was removed
  let cp; try { cp = nodeReq()("child_process"); } catch (e) { return done("Node.js is off in this panel: restart After Effects."); }
  if (!AG.exe) return done("Claude Code was not found: press Check again.");
  const opt = { windowsHide: true, timeout: 30000, cwd: S.root || undefined };
  // the flag on screen can be minutes old: read again and remove only if it is still a duplicate right now
  svcStatus(name, true).then(() => {
    if (!AG.stray[name]) return done("It is no longer a duplicate, so nothing was removed.");
    cp.execFile(AG.exe, ["mcp", "get", name], opt, (err, out) => {
      const m = /Scope:\s*(\w+)/i.exec(clean(out)), scope = m && m[1].toLowerCase();
      if (!scope) return done("Could not find the duplicate \"" + name + "\" from this folder. In a terminal: claude mcp get " + name);
      if (scope === "project") return done("The duplicate is in this project's .mcp.json: delete its \"" + name + "\" entry by hand.");
      cp.execFile(AG.exe, ["mcp", "remove", name, "-s", scope], opt, (e) => { MCPLIST = null; done(e ? "Could not remove it: " + e.message : null); });
    });
  });
}
// The first `claude mcp list` after a change can leave the Claude account's connectors out (74 lines, then 75 with the same setup):
// "not connected" is believed only after another read, so a connected service is not shown as missing and never gets a second server.
async function confirmStatus(name, st) {
  for (let left = st === "missing" ? 2 : st === "auth" ? 1 : 0; left > 0 && (st === "missing" || st === "auth"); left--) {
    await new Promise((r) => setTimeout(r, 3000)); st = await svcStatus(name, true);
  }
  return st;
}
// Everything a person needs to send when something does not connect (see listForDiagnostics and redactSecrets for what is hidden)
async function copyDiagnostics() {
  let req, cp, os; try { req = nodeReq(); cp = req("child_process"); os = req("os"); } catch (e) { return toast("Node.js is off in this panel: restart After Effects.", true); }
  if (!AG.exe) return toast("Claude Code was not found: nothing to report yet.", true);
  const run = (args) => new Promise((r) => cp.execFile(AG.exe, args, { timeout: 45000, windowsHide: true, cwd: S.root || undefined }, (e, o, er) => r((String(o || "") + String(er || "")).trim() || (e ? "error: " + e.message : ""))));
  const [ver, list] = await Promise.all([run(["--version"]), mcpList(true).then((x) => listForDiagnostics(x.out) || (x.err ? "error: " + x.err.message : ""))]);
  const txt = redactSecrets(["Motion DNA diagnostics", `platform: ${process.platform} ${process.arch} (${os.release()})`, `claude: ${AG.exe}`, `version: ${ver}`,
    `signed in: ${AG.logged} (${AG.method || "?"})`, `status: ${JSON.stringify(AG.svc || {})} figma=${AG.figma}`, `duplicates: ${JSON.stringify(AG.stray || {})}`, "", "claude mcp list:", list].join("\n"), os.homedir());
  try { await navigator.clipboard.writeText(txt); toast("Diagnostics copied: paste them where you ask for help."); } catch (e) { toast("Could not copy: " + e.message, true); }
}
function figmaStatus() { return svcStatus("figma", true).then((st) => { AG.figmaServer = AG.server && AG.server.figma; return st; }); }
document.addEventListener("DOMContentLoaded", () => {
  for (const id of ["st-claude", "st-figma", "st-codex"]) { const b = document.getElementById(id); if (b) b.onclick = openSetup; }
});
setTimeout(() => { connStatus(); setInterval(connStatus, 10 * 60 * 1000); }, 2500);

function authStatus() {   // claude auth status: JSON with loggedIn and authMethod (none, claude.ai, oauth_token, api_key…)
  return new Promise((resolve) => {
    try {
      nodeReq()("child_process").execFile(AG.exe, ["auth", "status"], { timeout: 20000, windowsHide: true }, (err, out) => {
        try { const j = JSON.parse(out); AG.method = j.authMethod || ""; resolve(j.loggedIn === true); } catch (e) { resolve(null); }
      });
    } catch (e) { resolve(null); }
  });
}
// macOS has no "python" (only python3), and AE's PATH misses Homebrew: use the first python3 that exists
function pyExe() {
  if (typeof process === "undefined" || !nodeReq()) return "python";
  const fs = nodeReq()("fs");
  try {   // the Python setup.py ran with (it writes panel/.python): never the Windows Store stub or a Python without the tools
    const p = fs.readFileSync((S.root || ".") + "/panel/.python", "utf8").trim();
    if (p && fs.existsSync(p)) return p;
  } catch (e) {}
  if (process.platform === "win32") return "python";
  return ["/opt/homebrew/bin/python3", "/usr/local/bin/python3", "/Library/Frameworks/Python.framework/Versions/Current/bin/python3", "/usr/bin/python3"]
    .find((p) => { try { return fs.existsSync(p); } catch (e) { return false; } }) || "python3";
}
const SAFE_TOOLS = ["mcp__motion-dna"];
// one call each, from the same `AG.server`, so the two lists always see the same names
const fullTools = () => fullToolsFor(genNamesFrom(AG.server)), neverTools = () => neverToolsFor(genNamesFrom(AG.server));

const TEMPLATES = [
  ["Figma → animate", "Take the frames from this Figma file: <paste URL>. Import their assets into After Effects as editable layers and animate them in the <style> style. Render a few check frames and tell me what you built."],
  ["Figma → AE, mark AI", "Take the frames from this Figma file: <paste URL>. Import their assets into After Effects as editable layers and animate them in the <style> style. The layers named \"AI · …\" in Figma become AI video: mark them for Flora and leave them as placeholders. Render a few check frames and tell me which layers you marked."],
  ["Brand this comp", "Animate the open comp in the active brand's style: use its curves and timing benchmarks, follow its rules, then render a frame to check."],
  ["Review vs brand", "Review the open comp against the active brand's rules and timing. List what breaks them, without changing anything."],
  ["Explain selection", "Describe the animation on the selected layers: properties, durations in frames, curves, and which Motion DNA preset or curve is closest."],
];
// an open request gets a brief first (read_brief: what fits, what is missing, 2-3 routes); a precise order runs at once
const BRIEF_ASK = "If my order is an open request for a video or a piece (not a precise action on layers), call read_brief with my words first, ask me only its questions (short, with options), propose its 2-3 routes in plain words and build the one I choose; then record my choice with read_brief chose=[ids]. A precise order: just do it.";
const EXISTING_ASK ="If a layer I point to already has animation, modify it (keep its keyframe values; change timing, curves and style) unless I say replace; if it has none, create it.";
// AI video marked in Figma: a layer named "AI · …" there becomes a placeholder in the comp, marked in its layer
// (comment + Flora label colour, host.jsx mdna_flora_*), so the mark travels with the project.
const FLORA_ASK = "AI video marked in Figma: layers named \"AI · …\" there (any text after it is a hint for the prompt) are placeholders for AI video. After importing from Figma, mark them with flora_mark (status \"marked\") and leave them as placeholders; type, backgrounds, shaders and shapes are never AI: animate them with keyframes. For now nothing is sent to Flora from the marks: say which layers you marked.";
const RULE_ASK = "When I give you a review note or a correction, apply it, then end your reply with one line per note in exactly this form: " +
  "RULE: <category> | <one instruction anyone can follow without context> | <why, in a few words>. Categories: layout, typography, motion, " +
  "effects, color, audio, edit, process. Do not save rules yourself: the panel asks me where to keep them.";

async function contextBlock() {
  const lines = [`[Motion DNA panel · Agent. Motion DNA (library, tools, rules): ${S.root}; follow its CLAUDE.md. Keep replies short: what changed and what needs my decision (put a question first), in one to three sentences; no step-by-step narration or tool output, the panel shows the steps. Ask before any paid generation. Never save the After Effects project unless I ask. Build everything as editable After Effects layers, never one rendered MP4 unless I ask for a render; a picture I have not given you becomes a 'PLACEHOLDER · <what goes here>' precomp at its final size that I can replace later (CLAUDE.md › Editable by default). Before you call a build done, run check_layout and fix its warnings (or say why one stays), then add_sound for its sound effects unless I asked for silence or it plays muted.]`];
  if (!PJ && scope().kind === "brand") lines.push(`You are in the folder of the brand ${scope().name} (${scope().dir}): this conversation is for everything about that brand.`);
  if (PJ) {
    lines.push(`Project: ${PJ.p.name}, folder ${PJ.dir} (your working folder: put what you make in its subfolders, never in the Motion DNA repo).`);
    if (PJ.p.aep) lines.push(`This project's After Effects file: ${PJ.p.aep}. If the open After Effects project is another file, ask before building there.`);
    const pr = (PJ.p.rules || []).slice(-12).map((r) => `- ${r.rule}`);
    if (pr.length) lines.push("Project rules:\n" + pr.join("\n"));
  }
  if (AG.ctx.brand && typeof activeBrand === "function" && activeBrand()) { const b = activeBrand(); lines.push(`Active brand: ${b.name} (slug ${b.slug}): read it with get_brand before animating and follow its rules.`); }
  if (AG.ctx.comp || AG.ctx.selection) {
    const c = parse(await call("mdna_context"));
    if (AG.ctx.comp && c.comp) lines.push(`Open comp: "${c.comp.name}" ${c.comp.width}x${c.comp.height} @ ${c.comp.fps} fps, ${c.comp.duration} s, ${c.comp.layers} layers.`);
    if (AG.ctx.comp && c.project) lines.push(`After Effects project: ${c.project}`);
    if (AG.ctx.selection) lines.push(c.selected && c.selected.length ? `Selected layers (${c.selected.length}): ${c.selected.join(", ")}.`
      : "No layers are selected: an order about \"the selected layers\" means every layer of the open comp.");
  }
  if (AG.mode === "full") {
    AG.svc = AG.svc || {};
    AG.svcAt = AG.svcAt || {};
    for (const n of ["krea", "flora"]) {   // re-checked every 5 minutes, and never more than 3 s on the way to a message
      if (AG.svc[n] != null && Date.now() - (AG.svcAt[n] || 0) < (AG.svc[n] === "connected" ? 300000 : 60000)) continue;   // "not connected" is asked again after a minute
      const st = await Promise.race([svcStatus(n), new Promise((r) => setTimeout(() => r(null), 3000))]);
      if (st) {
        // one unconfirmed bad read (the account's connectors missing from the list) must not undo a service Setup confirmed as
        // connected: it takes two in a row, the second asked again after a minute
        AG.svcMiss = AG.svcMiss || {};
        const f = foldStatus(AG.svc[n], AG.svcMiss[n], st);
        AG.svc[n] = f.svc; AG.svcMiss[n] = f.miss;
        AG.svcAt[n] = f.hold ? Date.now() - 240000 : Date.now();
      }
    }
    const on = ["krea", "flora"].filter((n) => AG.svc[n] === "connected").map((n) => SVC[n].label);
    const unsure = ["krea", "flora"].some((n) => AG.svc[n] == null || AG.svc[n] === "unknown");
    lines.push((on.length ? `Generators connected: ${on.join(", ")}.` : unsure ? "Generator status unknown: if Krea or Flora tools are available, use them."
      : "No generator looks connected (Krea or Flora: Project › Connect); if Krea or Flora tools are available anyway, use them.") +
      " When the order needs footage, stills, textures or audio that the library and list_assets do not have: list the assets the video needs" +
      " (what, size and fps of the comp, seconds, which references keep characters and style consistent), quote the cost (USD, or the provider's credits when it gives no USD price; use a free preflight when the tool has one) and wait for my yes;" +
      " then generate with Krea or Flora, bring each result in with import_media (dest = the project's generated folder), place it (keep the clip's own frame rate: reinterpreting it changes its speed), and check with render_frame." +
      " Figma frames come in through the Figma tools (export the layers, then import_media).");
  } else lines.push("Safe mode: only the Motion DNA tools. If the order needs generated footage or Figma, say that it needs Full mode.");
  lines.push(EXISTING_ASK, RULE_ASK, BRIEF_ASK + (PJ ? ` (project_dir: ${PJ.dir})` : ""));
  if (AG.mode === "full") lines.push(FLORA_ASK, "Other apps you can use when they are connected: Google Drive (search, read and download files; create a file only when I ask), Slack (search and read; write a draft for me to send, never send a message) and Blender (through its MCP, when Blender is open with its add-on). " +
    "Downloaded files go in the project folder, never in the Motion DNA repo.");
  return lines.join("\n");
}

// The chat shown in the panel belongs to the folder it works in (a project, a brand, or Motion DNA itself): switching
// project shows that project's chat. A project or brand also keeps it on disk, in <folder>/claude/: agent-chat.md (what
// was asked, answered and made, readable by anyone) and sessions/<id>.jsonl (Claude Code's full transcript), so the
// conversation travels with the project's folder.
function logKey() { const sc = typeof scope === "function" && S.root ? scope() : null; return sc && sc.kind !== "repo" ? "agentLog:" + sc.dir : "agentLog"; }
function syncLog() { const k = logKey(); if (AG.logKey !== k) { AG.logKey = k; AG.log = store.get(k, []); } }
function saveLog() { syncLog(); store.set(AG.logKey, AG.log.slice(-200)); }
function push(role, text, extra) {
  syncLog(); const m = Object.assign({ role, text }, extra || {});
  AG.log.push(m); saveLog(); writeChat(m); if (agent.draw) agent.draw();
}
function writeChat(m) {   // the readable copy in the project's (or brand's) folder
  const sc = scope(); if (sc.kind === "repo" || !nodeReq()) return;
  try {
    const fs = nodeReq()("fs"), path = nodeReq()("path"), file = path.join(claudeDir(sc.dir), "agent-chat.md");
    fs.mkdirSync(path.dirname(file), { recursive: true });
    if (!fs.existsSync(file)) fs.writeFileSync(file, `# ${sc.name} · Agent conversation\n\nWritten by the Motion DNA panel. The full transcript of each conversation is in sessions/.\n`);
    const t = new Date().toISOString().replace("T", " ").slice(0, 16);
    const line = { you: `\n## ${t} · Order\n\n${m.text}\n` + (m.files && m.files.length ? "\n" + m.files.map((f) => `- Image: ${f}`).join("\n") + "\n" : ""), agent: `\n${m.text}\n`, step: `- ${m.text}\n`, error: `\n> Error: ${m.text}\n`, done: `\n*${m.text}*\n`,
      rule: `\n> Rule proposed: ${m.text}\n`, media: `\n**${m.text}**\n\n${(m.items || []).map((x, i) => `- Output ${i + 1} (${x.kind}): ${x.src.startsWith("data:") ? "inline image" : x.src}`).join("\n")}\n` }[m.role];
    if (line) fs.appendFileSync(file, line);
  } catch (e) {}
}
function keepTranscript(id) {   // after each order: Claude Code's transcript copied next to the project
  const sc = scope(); if (!id || sc.kind === "repo" || !nodeReq()) return;
  try {
    const fs = nodeReq()("fs"), path = nodeReq()("path"), src = sessionFile(id, sc.dir), dir = path.join(claudeDir(sc.dir), "sessions");
    if (!fs.existsSync(src)) return;
    fs.mkdirSync(dir, { recursive: true }); fs.copyFileSync(src, path.join(dir, id + ".jsonl"));
  } catch (e) {}
}

// ---------- projects and conversations ----------
// Where the agent works, and which conversation it continues: the open project (a video), else the active brand's own
// folder (its workspace: everything about that brand), else the Motion DNA folder. Each one keeps its conversation, and
// the same conversation opens in the Claude app. Conversation ids are per computer: brand.json keeps them under
// "claude", which is never exported.
function scope() {
  if (PJ) return { kind: "project", name: PJ.p.name, dir: PJ.dir, owner: PJ.p, save: saveProjectQuiet };
  const x = typeof activeSlug === "function" ? brandOf(activeSlug()) : null;
  if (x && x.dir && x.where !== "template") { x.b.claude = x.b.claude || {}; return { kind: "brand", name: x.b.name, dir: x.dir, owner: x.b.claude, save: () => saveBrand(x), x }; }
  return { kind: "repo", name: "Motion DNA", dir: S.root, owner: null };
}
const cwdNow = () => scope().dir;
const sessionNow = () => { const sc = scope(); return sc.owner ? sc.owner.session || null : AG.session; };
function scopeText() {
  const sc = scope(), b = activeBrand();
  if (sc.kind === "project") return `Working in: video "${sc.name}"` + (b ? ` · brand ${b.name}` : "");
  if (sc.kind === "brand") return `Working in: brand ${sc.name} (its folder and conversation)`;
  return "Working in: Motion DNA · no brand or project yet";
}
function claudeProjectDir(cwd) {   // where Claude Code keeps the conversations of a folder (~/.claude/projects/<cwd with - >)
  const path = nodeReq()("path"), os = nodeReq()("os");
  return path.join(os.homedir(), ".claude", "projects", cwd.replace(/[^A-Za-z0-9]/g, "-"));
}
function sessionFile(id, cwd) { return nodeReq()("path").join(claudeProjectDir(cwd || cwdNow()), id + ".jsonl"); }
function recentSessions(cwd) {   // [{id, mtime, title}] newest first, with the first thing the user asked
  const fs = nodeReq()("fs"), path = nodeReq()("path"), dir = claudeProjectDir(cwd), out = [];
  let files = []; try { files = fs.readdirSync(dir).filter((f) => f.endsWith(".jsonl")); } catch (e) { return out; }
  for (const f of files) {
    const full = path.join(dir, f); let st; try { st = fs.statSync(full); } catch (e) { continue; }
    let title = "";
    try {
      const fd = fs.openSync(full, "r"), buf = Buffer.alloc(Math.min(st.size, 65536)); fs.readSync(fd, buf, 0, buf.length, 0); fs.closeSync(fd);
      for (const line of buf.toString("utf8").split("\n")) {
        let m; try { m = JSON.parse(line); } catch (e) { continue; }
        if (m.type !== "user" || !m.message) continue;
        const c = m.message.content, t = typeof c === "string" ? c : (Array.isArray(c) ? (c.find((x) => x.type === "text") || {}).text : "");
        if (!t) continue;
        title = t.split("\n\n---\n[Motion DNA panel")[0];
        if (title) break;
      }
    } catch (e) {}
    out.push({ id: f.replace(/\.jsonl$/, ""), mtime: st.mtimeMs, title: (title || "(no message)").replace(/\s+/g, " ").slice(0, 80) });
  }
  return out.sort((a, b) => b.mtime - a.mtime).slice(0, 15);
}
async function loadProject() {
  const r = await call("mdna_project_find", "");
  const prev = PJ && PJ.dir;
  PJ = r && r !== "null" && !String(r).startsWith("ERR") ? parse(r) : null;
  if (PJ && PJ.error) PJ = null;
  if (PJ) { PJ.p.sessions = PJ.p.sessions || []; PJ.p.rules = PJ.p.rules || []; }
  if ((PJ && PJ.dir) !== prev) {
    if (PJ && PJ.p.brand && typeof setActive === "function" && brandOf(PJ.p.brand) && activeSlug() !== PJ.p.brand) setActive(PJ.p.brand);
    if (agent.render) agent.render();
  }
}
async function saveProjectQuiet() { if (PJ) { const r = await call("mdna_project_save", { dir: PJ.dir, text: JSON.stringify(PJ.p, null, 1) + "\n" }); if (String(r).startsWith("ERR")) report(r); } }
function onBrandChange(slug) { if (PJ && PJ.p.brand !== slug) { PJ.p.brand = slug || null; saveProjectQuiet(); if (agent.render) agent.render(); } }
function setSession(id, title) {
  const sc = scope();
  if (sc.owner) {
    sc.owner.sessions = sc.owner.sessions || [];
    if (id && !sc.owner.sessions.some((s) => s.id === id)) sc.owner.sessions.push({ id, title: (title || "").slice(0, 80), started: today() });
    sc.owner.session = id; sc.save();
  } else { AG.session = id; store.set("agentSession", id); }
}
// Opens the conversation in the Claude app (Code tab), where it stays in the sidebar. No conversation yet: the panel
// starts it with a first message that names it ("Motion DNA · Brand: Vela"), then opens it.
function openInClaudeApp(id) {
  if (typeof codexOnly === "function" && codexOnly()) return toast("This brand is Codex only (client policy): Claude stays off.", true);
  const sc = scope();
  if (!id) {
    if (AG.proc) return toast("Wait for the current order to finish.", true);
    const intro = sc.kind === "brand" ? `Motion DNA · Brand: ${sc.name}. This conversation is for everything about this brand: its rules, curves, timing and reviews. Read it with get_brand (${sc.x.b.slug}) and answer in one short line that you are ready.`
      : sc.kind === "project" ? `Motion DNA · Video: ${sc.name}. This conversation is for everything about this video. Read the brief and the brand if there is one, and answer in one short line that you are ready.`
      : "Motion DNA · General. Answer in one short line that you are ready.";
    AG.afterRun = () => { const n = sessionNow(); if (n) openInClaudeApp(n); };
    toast("Starting the conversation, then it opens in the Claude app…");
    return runAgent(intro);
  }
  runDesktop(id, (err, how) => {
    if (err) toast("Could not open the Claude app (" + (err || "update Claude Code") + "). Use the terminal command instead.", true);
    else toast(how === "terminal" ? "Opening the Claude app through Terminal: if nothing opens, read its window." : "Opened in the Claude app: it stays in its sidebar.");
  });
}
// `claude --desktop` needs a terminal: Claude Code 2.1.30x refuses it when its output is redirected ("can't run
// non-interactively"), and the panel has none. Windows: a minimized console runs it, with stderr and the exit code in
// temp files the panel reads. macOS: a Terminal window runs it (the exit status cannot be read there, so the panel says where to look).
function runDesktop(id, done) {
  const req = nodeReq(), cp = req("child_process"), fs = req("fs"), path = req("path"), os = req("os");
  if (!/^[0-9a-f-]{8,64}$/i.test(String(id))) return done("not a conversation id: " + id);
  const last = (s) => String(s || "").replace(/\x1b\[[0-9;]*m/g, "").trim().split("\n").pop();
  if (process.platform !== "win32") {   // macOS: Terminal gives claude the terminal it needs (the helper login and update use); its window shows any error
    const shq = (s) => "'" + String(s).replace(/'/g, "'\\''") + "'";
    macTerminal(`cd ${shq(cwdNow())} && ${shq(AG.exe)} --desktop --resume ${id}; exit`);
    return done(null, "terminal");
  }
  let dir;
  try { dir = fs.mkdtempSync(path.join(os.tmpdir(), "mdna-desktop-")); } catch (e) { return done(e.message); }
  const errF = path.join(dir, "err.txt"), codeF = path.join(dir, "code.txt"), bat = path.join(dir, "open.cmd");
  fs.writeFileSync(bat, `@cd /d "${cwdNow()}"\r\n@"${AG.exe}" --desktop --resume ${id} 2>"${errF}"\r\n@>"${codeF}" echo %errorlevel%\r\n`);
  cp.exec(`start "Claude" /min cmd /c "${bat}"`, { windowsHide: true }, (e) => { if (e) { clearInterval(t); try { fs.rmSync(dir, { recursive: true, force: true }); } catch (x) {} done(e.message); } });
  const t0 = Date.now(), t = setInterval(() => {
    let code = null;
    try { code = fs.readFileSync(codeF, "utf8").trim(); } catch (e) {}
    if (code === null || code === "") { if (Date.now() - t0 < 30000) return; code = "timeout"; }
    clearInterval(t);
    let er = ""; try { er = fs.readFileSync(errF, "utf8"); } catch (e) {}
    try { fs.rmSync(dir, { recursive: true, force: true }); } catch (e) {}
    done(code === "0" ? null : last(er) || (code === "timeout" ? "no answer after 30 s" : "exit code " + code));
  }, 500);
}
// the files Claude reads when it works in a brand's folder or a project's folder (written once, never overwritten)
async function ensureClaudeFolder(dir, kind, name, slug) {
  const has = async (f) => !String(await call("mdna_read_file", dir + "/" + f)).startsWith("ERR");
  const mcp = JSON.stringify({ mcpServers: { "motion-dna": { command: pyExe(), args: [S.root + "/tools/mcp/ss_motion_mcp.py"] } } }, null, 1) + "\n";
  const md = kind === "brand"
    ? `# ${name} · a Motion DNA brand\n\nEverything about this brand happens in this folder and its conversation.\n\n` +
      `- **brand.json** (here): the brand's rules, curves and timing. Read it with \`get_brand\` (slug \`${slug}\`) before animating; ` +
      `save every review note with \`add_brand_note\`.\n- **projects/**: one folder per video for this brand, each with its own conversation.\n` +
      `- Motion DNA (library, tools, rules) lives in \`${S.root}\`: read its CLAUDE.md. The \`motion-dna\` MCP server is in .mcp.json.\n\n` +
      `To share this brand, the panel's Brands › ${name} › Download to share writes one file (\`${slug}.motiondna-brand.json\`); ` +
      `the other person imports it. Never put this brand in the Motion DNA repo.\n`
    : "";
  if (md && !(await has("CLAUDE.md"))) await call("mdna_write_file", { path: dir + "/CLAUDE.md", text: md });
  if (!(await has(".mcp.json"))) await call("mdna_write_file", { path: dir + "/.mcp.json", text: mcp });
}
function resumeCommand(id) {
  return process.platform === "win32" ? `cd "${cwdNow()}"; & "${AG.exe}" --resume ${id}` : `cd "${cwdNow()}" && "${AG.exe}" --resume ${id}`;
}

// ---------- run ----------
function busyElsewhere(id) {   // the conversation file changed in the last 20 s and not by us: it is open somewhere else
  if (!id) return false;
  try { return Date.now() - nodeReq()("fs").statSync(sessionFile(id)).mtimeMs < 20000; } catch (e) { return false; }
}
function logUsage(row) {
  try {
    const fs = nodeReq()("fs"), path = nodeReq()("path");
    const file = PJ ? path.join(claudeDir(PJ.dir), "usage.csv") : path.join(S.root, "bridge", "usage.local.csv");
    fs.mkdirSync(path.dirname(file), { recursive: true });
    if (!fs.existsSync(file)) fs.writeFileSync(file, "date,session,seconds,turns,cost_usd_estimate,tokens,mode,order\n");
    fs.appendFileSync(file, row.map((v) => /[",\n]/.test(String(v)) ? '"' + String(v).replace(/"/g, '""') + '"' : v).join(",") + "\n");
  } catch (e) {}
}
function splitRules(text) {   // RULE: category | rule | why  lines become proposals; the rest is the answer
  const rules = [], keep = [];
  for (const line of text.split("\n")) {
    // "RULE: motion | rule | why", and the looser "RULE (motion): rule" some answers use
    const m = line.match(/^\s*[*_]*RULE[*_]*\s*(?:\(([a-z]+)\))?\s*:?[*_]*\s*(?:([a-z]+)\s*\|)?\s*(.+?)\s*(?:\|\s*(.*?))?\s*$/i);
    if (m && m[3]) {
      const cat = (m[2] || m[1] || "").toLowerCase();
      rules.push({ category: RULE_CATS.includes(cat) ? cat : "process", rule: m[3].replace(/\s*[*_(]*saved as .*$/i, "").trim(), why: (m[4] || "").trim() });
    } else keep.push(line);
  }
  return { text: keep.join("\n").trim(), rules };
}
async function runAgent(prompt, images = []) {
  if (AG.proc) return;
  if (typeof codexOnly === "function" && codexOnly()) return toast("This brand is Codex only (client policy): Claude stays off. Work on it from Codex.", true);
  const cp = nodeReq()("child_process");
  let sid = sessionNow();
  if (busyElsewhere(sid) && !confirm("This conversation was used in the last seconds somewhere else (the Claude app or a terminal).\nMessages from both would mix. Send anyway?")) return;
  // busy from the first moment: building the context can take seconds, and a second Enter must not start a second run
  AG.cancelled = false; AG.proc = { kill: () => { AG.cancelled = true; AG.proc = null; agent.draw(); } };
  push("you", prompt, images.length ? { images: images.map((x) => x.thumb), files: saveAttachments(images), videos: images.filter((x) => x.kind === "video").map((x) => x.dur) } : null);
  const videoNote = images.filter((x) => x.kind === "video").map((x) => `Attached video "${x.name}": ${x.path} (${x.dur.toFixed(1)} s, ${x.w}x${x.h}, ${x.fps} fps). ` +
    `Its frames follow in order, at ${x.frames.map((f) => f.t.toFixed(1) + " s").join(", ")}. You cannot play it: read it from these frames` +
    (AG.mode === "full" ? "; for a closer look at a moment, extract more frames from that file with ffmpeg, or import it into After Effects as a reference layer." : ".")).join("\n");
  images = images.flatMap((x) => x.kind === "video" ? x.frames : [x]);
  let full;
  try { full = prompt + (videoNote ? "\n\n" + videoNote : "") + "\n\n---\n" + (await contextBlock()); }
  catch (e) { AG.proc = null; push("error", "Could not read the context: " + e.message); return; }
  if (AG.cancelled) { push("error", "Stopped."); return; }
  const servers = { "motion-dna": { command: pyExe(), args: [S.root + "/tools/mcp/ss_motion_mcp.py"] } };
  const bl = AG.mode === "full" ? blenderServer() : null; if (bl) servers.blender = bl;
  const mcp = JSON.stringify({ mcpServers: servers });
  // with images the order goes on stdin as one user message (text + images); without, as the -p argument
  const args = [...(images.length ? ["-p", "--input-format", "stream-json"] : ["-p", full]), "--output-format", "stream-json", "--verbose", "--mcp-config", mcp,
    "--allowedTools", ...(AG.mode === "full" ? fullTools() : SAFE_TOOLS), "--disallowedTools", ...neverTools()];
  if (AG.mode !== "full") args.push("--strict-mcp-config");   // Safe: only Motion DNA, not every server of the account
  if (scope().kind !== "repo") args.push("--add-dir", S.root);
  if (sid) args.push("--resume", sid);
  const env = Object.assign({}, process.env, { CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD: "1" });
  delete env.ANTHROPIC_API_KEY;   // headless runs would bill the API key instead of the signed-in subscription
  const t0 = Date.now();
  let buf = "", gotResult = false;
  AG.toolOf = {};
  AG.proc = cp.spawn(AG.exe, args, { cwd: cwdNow(), windowsHide: true, env });
  if (images.length) {
    const content = [{ type: "text", text: full }].concat(images.map((x) => ({ type: "image", source: { type: "base64", media_type: x.type, data: x.data } })));
    AG.proc.stdin.write(JSON.stringify({ type: "user", message: { role: "user", content } }) + "\n"); AG.proc.stdin.end();
  }
  agent.draw();
  AG.proc.stdout.on("data", (d) => {
    buf += d.toString();
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
      if (!line) continue;
      let m; try { m = JSON.parse(line); } catch (e) { continue; }
      if (m.session_id && m.session_id !== sid) { sid = m.session_id; setSession(sid, prompt); }
      if (m.type === "assistant" && m.message && m.message.content) {
        for (const c of m.message.content) {
          if (c.type === "text" && /Failed to authenticate|OAuth session expired|Please run \/login|Invalid API key|not logged in/i.test(c.text)) {
            AG.logged = false; setDot("st-claude", false, "Claude Code: the sign-in expired. Click to sign in again.");
            push("error", "Claude Code's sign-in expired. Agent › Setup › Sign in to Claude, then send the order again.");
            if (agent.showSetup) agent.showSetup();
            continue;
          }
          if (c.type === "text" && c.text.trim()) {
            const sp = splitRules(c.text.trim());
            if (sp.text) push("agent", sp.text);
            for (const r of sp.rules) push("rule", r.rule, { rule: r, state: null });
          }
          if (c.type === "tool_use") { push("step", stepText(c)); AG.toolOf[c.id] = c.name; }
        }
      } else if (m.type === "user" && m.message && Array.isArray(m.message.content)) {
        for (const c of m.message.content) if (c.type === "tool_result") mediaFromResult(AG.toolOf[c.tool_use_id], c.content);
      } else if (m.type === "result") {
        gotResult = true;
        const secs = Math.round((m.duration_ms || Date.now() - t0) / 1000);
        const total = +m.total_cost_usd || 0, cost = Math.max(0, total - (AG.costSeen[sid] || 0)); AG.costSeen[sid] = total; store.set("agentCost", AG.costSeen);
        const u = m.usage || {}, tokens = (u.input_tokens || 0) + (u.output_tokens || 0) + (u.cache_read_input_tokens || 0) + (u.cache_creation_input_tokens || 0);
        logUsage([new Date().toISOString(), sid || "", secs, m.num_turns || "", cost.toFixed(4), tokens, AG.mode, prompt.slice(0, 120)]);
        const costTxt = total ? ` · ≈ $${cost.toFixed(2)} (conversation $${total.toFixed(2)}, estimate)` : "";
        if (m.is_error) push("error", (m.result || m.subtype || "The agent stopped with an error.") + ` · ${secs}s`);
        else push("done", `Done in ${secs}s` + (m.num_turns ? ` · ${m.num_turns} turns` : "") + (tokens ? ` · ${Math.round(tokens / 1000)}k tokens` : "") + costTxt);
      }
    }
  });
  let err = "";
  AG.proc.stderr.on("data", (d) => { err += d.toString(); });
  AG.proc.on("close", (code) => {
    keepTranscript(sid);
    AG.proc = null;
    if (AG.afterRun) { const f = AG.afterRun; AG.afterRun = null; if (gotResult) setTimeout(f, 300); }
    if (!gotResult) push("error", code === null ? "Stopped." : (err.trim().split("\n").slice(-3).join(" ") || `Claude Code exited (${code}).`));
    agent.draw();
  });
  AG.proc.on("error", (e) => { AG.proc = null; push("error", "Could not start Claude Code: " + e.message); });
}
// Images in the chat: pasted (Ctrl+V), dropped, or picked with + Image. Each is scaled to 1568 px at most (what Claude
// reads best), sent with the order, and saved in the project's (or brand's) claude/attachments; the chat keeps a thumbnail.
async function readImage(file) {
  const url = await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(file); });
  const img = await new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = url; });
  const draw = (max, type, q) => { const s = Math.min(1, max / Math.max(img.width, img.height)), c = document.createElement("canvas");
    c.width = Math.round(img.width * s); c.height = Math.round(img.height * s); c.getContext("2d").drawImage(img, 0, 0, c.width, c.height); return c.toDataURL(type, q); };
  const type = file.type === "image/png" ? "image/png" : "image/jpeg";
  const full = draw(1568, type, 0.9);
  return { name: file.name || "pasted." + (type === "image/png" ? "png" : "jpg"), type, data: full.split(",")[1], thumb: draw(160, "image/jpeg", 0.8) };
}
function attachDir() {   // the project's (or brand's) claude/attachments, else a temp folder: never the Motion DNA repo
  const sc = scope(), path = nodeReq()("path"), os = nodeReq()("os");
  return sc.kind === "repo" ? path.join(os.tmpdir(), "motion-dna-attachments") : path.join(claudeDir(sc.dir), "attachments");
}
function ffBin(name) {   // ffmpeg / ffprobe: on PATH, or Homebrew's on a Mac (After Effects' PATH often lacks it)
  if (process.platform === "win32") return name;
  const fs = nodeReq()("fs");
  return ["/opt/homebrew/bin/", "/usr/local/bin/"].map((d) => d + name).find((f) => fs.existsSync(f)) || name;
}
const ffRun = (name, args) => new Promise((ok, no) => nodeReq()("child_process").execFile(ffBin(name), args, { windowsHide: true, timeout: 60000, maxBuffer: 1 << 24 },
  (e, out, err) => (e ? no(new Error((err || e.message).toString().split("\n").slice(-2).join(" "))) : ok(out.toString()))));
// A video for the agent: Claude reads images, not video, so the clip is saved next to the project and 8 frames spread
// across it (with their times) go with the order, plus its length, size and frame rate.
async function readVideo(file) {
  const fs = nodeReq()("fs"), path = nodeReq()("path"), os = nodeReq()("os");
  if (file.size > 500 * 1024 * 1024) throw new Error("videos up to 500 MB");
  const dir = attachDir(); fs.mkdirSync(dir, { recursive: true });
  const stamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
  const dest = path.join(dir, `${stamp}_${(file.name || "video.mp4").replace(/[^\w.-]+/g, "_")}`);
  fs.writeFileSync(dest, Buffer.from(await file.arrayBuffer()));
  const info = JSON.parse(await ffRun("ffprobe", ["-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate:format=duration", "-of", "json", dest]));
  const st = (info.streams || [])[0] || {}, dur = +((info.format || {}).duration) || 0;
  const [fn, fd] = String(st.r_frame_rate || "0/1").split("/").map(Number), fps = fd ? Math.round(fn / fd * 100) / 100 : 0;
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "mdna-frames-")), frames = [], n = dur > 0 ? 8 : 1;
  for (let i = 0; i < n; i++) {
    const tt = dur > 0 ? dur * (i + 0.5) / n : 0, out = path.join(tmp, `f${i}.jpg`);
    await ffRun("ffmpeg", ["-v", "error", "-y", "-ss", tt.toFixed(3), "-i", dest, "-frames:v", "1", "-vf", "scale='min(1024,iw)':-2", "-q:v", "4", out]);
    if (fs.existsSync(out)) frames.push({ t: tt, type: "image/jpeg", data: fs.readFileSync(out).toString("base64") });
  }
  try { fs.rmSync(tmp, { recursive: true, force: true }); } catch (e) {}
  if (!frames.length) throw new Error("no frames could be read");
  const small = await new Promise((ok) => { const i = new Image(); i.onload = () => { const s = 160 / Math.max(i.width, i.height), c = document.createElement("canvas");
    c.width = Math.round(i.width * s); c.height = Math.round(i.height * s); c.getContext("2d").drawImage(i, 0, 0, c.width, c.height); ok(c.toDataURL("image/jpeg", 0.8)); }; i.src = "data:image/jpeg;base64," + frames[0].data; });
  return { kind: "video", name: file.name || "video", path: dest.split("\\").join("/"), dur, w: st.width || 0, h: st.height || 0, fps, frames, thumb: small };
}
function saveAttachments(images) {
  const sc = scope(); if (sc.kind === "repo" || !nodeReq()) return [];
  try {
    const fs = nodeReq()("fs"), path = nodeReq()("path"), dir = path.join(claudeDir(sc.dir), "attachments"), stamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
    fs.mkdirSync(dir, { recursive: true });
    return images.map((x, i) => { if (x.kind === "video") return x.path;
      const f = path.join(dir, `${stamp}_${i + 1}_${x.name.replace(/[^\w.-]+/g, "_")}`); fs.writeFileSync(f, Buffer.from(x.data, "base64")); return f.split("\\").join("/"); });
  } catch (e) { return []; }
}
function stepText(c) {
  const n = c.name.replace(/^mcp__motion-dna__/, "").replace(/^mcp__(claude_ai_)?[Ff]igma__/, "Figma · ").replace(/^mcp__(claude_ai_)?[Kk]rea__/, "Krea · ").replace(/^mcp__(claude_ai_)?[Ff]lora__(flora_)?/, "Flora · ").replace(/^mcp__/, "");
  const i = c.input || {};
  const hint = i.preset || i.name || i.file_path || i.path || i.url || i.command || i.pattern || "";
  return n + (hint ? " · " + String(hint).slice(0, 80) : "");
}
// ---------- previews of what Flora, Krea and Motion DNA make ----------
// Every result of a Flora or Krea tool (and Motion DNA's renders, downloads and imports) is read for images and clips:
// links to media files or to the services' media hosts, and local files. Each new batch becomes a card in the chat,
// like Flora's own widget in the Claude app: the outputs side by side, a click opens one full size.
const MEDIA_TOOL = /flora|krea|motion-dna__(render_frame|render_comp|import_media|add_asset)/i;
const MEDIA_HOST = /(^|\.)(flora\.ai|imagekit\.io|krea\.ai|cloudfront\.net|amazonaws\.com|googleapis\.com|r2\.cloudflarestorage\.com|supabase\.co)$/i;
const VIDEO_EXT = /\.(mp4|webm|mov|m4v)$/i, IMAGE_EXT = /\.(png|jpe?g|webp|gif|avif)$/i;
function mediaService(tool) { return /krea/i.test(tool) ? "Krea" : /flora/i.test(tool) && !/motion-dna/.test(tool) ? "Flora" : "Motion DNA"; }
function mediaFromResult(tool, content) {
  if (!tool || !MEDIA_TOOL.test(tool)) return;
  const text = typeof content === "string" ? content : (content || []).map((x) => x.type === "text" ? x.text : "").join("\n");
  const seen = new Set(AG.log.filter((m) => m.role === "media").flatMap((m) => m.items.map((x) => x.src)));
  const items = [], add = (src, kind, local) => { if (!seen.has(src) && !items.some((x) => x.src === src)) items.push({ src, kind, local }); };
  for (let u of text.match(/https:\/\/[^\s"'<>\\)\]]+/g) || []) {
    u = u.replace(/[.,;]+$/, "");
    let host = "", path = "";
    try { const x = new URL(u); host = x.hostname; path = x.pathname; } catch (e) { continue; }
    const kind = VIDEO_EXT.test(path) ? "video" : IMAGE_EXT.test(path) ? "image" : MEDIA_HOST.test(host) && !/\/api\/|\/mcp/.test(path) ? "unknown" : null;
    if (kind) add(u, kind, false);
  }
  for (const f of text.match(/(?<![A-Za-z])[A-Za-z]:[\\/](?![\\/])[^"'\n<>|*?]+?\.(png|jpe?g|webp|gif|mp4|webm|mov)\b/gi) || [])   // C:\…, never the s:// of https://
    add(f.replace(/\\/g, "/"), VIDEO_EXT.test(f) ? "video" : "image", true);
  // pictures the tool returned inline (a Motion DNA frame): small ones only, the log is kept in the panel's storage
  for (const x of Array.isArray(content) ? content : []) if (x.type === "image" && x.source && x.source.data && x.source.data.length < 400000)
    add(`data:${x.source.media_type || "image/png"};base64,${x.source.data}`, "image", false);
  if (!items.length) return;
  const svc = mediaService(tool), name = tool.replace(/^mcp__[^_]+(_[^_]+)*?__/, "").replace(/^(flora|krea)_/, "");
  push("media", `${svc} · ${name}`, { items: items.slice(0, 12), svc });
}
function openMedia(it) { if (it.local) call("mdna_open", it.src); else if (/^https:/.test(it.src)) openUrl(it.src); }
function mediaCard(m) {
  const tile = (it, i) => {
    const label = h("div", { class: "mlabel" }, (it.kind === "video" ? "▶ " : "") + "Output " + (i + 1));
    const src = it.local ? fileUrl(it.src) : it.src;
    const fallback = () => h("button", { class: "mbox mopen", title: "Open it full size", onclick: () => openMedia(it) }, it.kind === "video" ? "Video · open" : "Open");
    let el;
    if (it.kind === "video") {
      el = h("video", { class: "mbox", src, muted: true, loop: true, playsinline: true, preload: "metadata", title: "Click to play · double-click to open full size" });
      el.muted = true;
      el.addEventListener("click", () => (el.paused ? el.play() : el.pause()));
      el.addEventListener("dblclick", () => openMedia(it));
      el.addEventListener("error", () => el.replaceWith(fallback()));   // a codec After Effects' browser can't play
    } else {
      el = h("img", { class: "mbox", src, alt: "", loading: "lazy", title: "Click to open full size", onclick: () => openMedia(it) });
      el.addEventListener("error", () => {   // a media link with no extension may be a clip
        if (it.kind === "unknown") { it.kind = "video"; el.replaceWith(tile(it, i).lastChild); } else el.replaceWith(fallback());
      });
    }
    return h("div", { class: "mtile" }, label, el);
  };
  return h("div", { class: "msg media" },
    h("div", { class: "mhead" }, h("b", {}, m.svc || "Media"), h("span", { class: "dim" }, m.text.replace(/^[^·]+·\s*/, "")),
      h("span", { class: "mcount" }, `${m.items.length} output${m.items.length > 1 ? "s" : ""}`)),
    h("div", { class: "mgrid" }, ...m.items.map(tile)));
}
function stopAgent() { if (AG.proc) { try { AG.proc.kill(); } catch (e) {} } }

// a review note the agent turned into a rule: the user picks where it lives
async function keepRule(m, where) {
  const r = Object.assign({ uid: newUid() }, m.rule, { updated: today(), source: { project: PJ ? PJ.p.name : "", date: today(), by: whoAmI() || "agent" } });
  if (where === "brand") {
    const x = brandOf(activeSlug()); if (!x) return toast("Activate a brand first (Brands › open one › Activate).", true);
    x.b.rules.push(Object.assign({ id: x.b.rules.reduce((a, q) => Math.max(a, q.id || 0), 0) + 1 }, r)); await saveBrand(x); toast(`Saved to ${x.b.name}'s rules.`);
  } else if (where === "project") {
    if (!PJ) return toast("Open or create a project first (Project, the first tab).", true);
    PJ.p.rules.push(Object.assign({ id: PJ.p.rules.reduce((a, q) => Math.max(a, q.id || 0), 0) + 1 }, r)); await saveProjectQuiet(); toast(`Saved to ${PJ.p.name}'s rules.`);
  } else if (where === "general") {
    const order = `Add this as a general rule for every brand to CONTRIBUTING.md §9 (and to tools/check_layout.jsx if it can be checked automatically): "${r.rule}" (${r.category}; why: ${r.why || "review note"}).`;
    if (AG.mode !== "full") { navigator.clipboard && navigator.clipboard.writeText(order); toast("General rules change the repo: switch to Full mode and send it, or paste it into Claude Code (copied).", true); return; }
    m.state = where; saveLog(); runAgent(order); return;
  }
  m.state = where; saveLog(); agent.draw();
}

// ---------- the section ----------
function agent() {
  const sec = $("#sec-agent");
  const render = () => {
    sec.replaceChildren();
    if ((!IN_AE || !nodeReq()) && !window.__previewAgent) {   // __previewAgent: the GIF recorder, with Node stand-ins
      sec.append(h("div", { class: "card-box" }, h("b", {}, "Agent"), h("span", { class: "dim" },
        IN_AE ? "Node.js is not enabled in this panel yet: close and reopen the panel (Window > Extensions > Motion DNA)." : "The Agent runs inside After Effects (it starts Claude Code on this computer). The Library below works everywhere.")));
      sec.append(libraryView());
      return;
    }
    AG.node = true; AG.exe = AG.exe || findClaude();
    const modeSeg = h("div", { class: "seg small" }, ...[["safe", "Safe"], ["full", "Full"]].map(([k, l]) => h("button", {
      class: AG.mode === k ? "on" : "", title: k === "safe" ? "Only the Motion DNA tools (apply, layers, frames)" : "Also Figma, Krea, Flora, files and scripts (asks before paid generations; never commits or pushes)",
      onclick: () => { AG.mode = k; store.set("agentMode", k); render(); } }, l)));
    if (AG.tab === "project") AG.tab = "chat";   // Project is its own section now (the first tab)
    const tabsEl = h("div", { class: "seg agent-tabs" }, ...[["chat", "Chat"], ["library", "Prompt library"]].map(([k, l]) =>
      h("button", { class: AG.tab === k ? "on" : "", onclick: () => { AG.tab = k; store.set("agentTab", k); AG.libSel = null; render(); } }, l)));
    const where = h("button", { class: "projchip btn ghost", style: "text-align:left;padding:0", title: "Open the Project section", onclick: () => goSection("project") },
      scopeText());
    sec.append(h("div", { class: "kit-top" }, h("span", { class: "kit-title" }, "Agent"), modeSeg), tabsEl, where);
    sec.classList.toggle("chat-mode", AG.tab !== "library");   // the chat fills the panel: the log grows, the box and its tools sit at the bottom
    if (AG.tab === "library") sec.append(libraryView());
    else sec.append(chatView());
  };
  // Connect lives in the Project section: every "Connect" / "Setup" goes there with it open
  agent.showSetup = () => { AG.connectOpen = true; goSection("project"); projectSection(); };
  agent.render = () => { render(); projectSection(); };
  agent.render();
  authStatus().then((ok) => { const was = AG.logged; AG.logged = ok; if (was !== ok) render(); });
  loadProject(); setInterval(() => { if (!document.hidden) loadProject(); }, 30000);   // a call into AE: see pollAE
}

function chatView() {
  if (typeof codexOnly === "function" && codexOnly()) {   // client policy: no Claude on this brand's projects
    const b = activeBrand();
    return h("div", { class: "stack" }, h("div", { class: "card-box avoid" },
      h("b", {}, "Claude is off for " + b.name),
      h("span", {}, "Client policy: this brand is Codex only. The Agent chat does not start Claude here, and Motion DNA refuses requests from Claude Code while this brand is active."),
      h("span", { class: "dim" }, "Work on it from Codex: it drives After Effects through the same Motion DNA tools (the Codex chip in the header turns green when it is set up). To change this, open the brand › Overview › AI assistant.")));
  }
  const wrap = h("div", { class: "stack" });
  const logEl = h("div", { class: "agent-log" });
  const PLACEHOLDER = "Tell the agent what to do, e.g. \"Animate the selected layers in the brand's style\".\nCtrl+Enter sends.";
  const input = h("textarea", { class: "field agent-input", rows: 6, placeholder: PLACEHOLDER });
  if (AG.pending) { input.value = AG.pending; AG.pending = null; setTimeout(() => input.focus()); }
  const send = h("button", { class: "solid apply", onclick: () => go() }, "Send");
  const stop = h("button", { class: "solid remove", onclick: stopAgent }, "Stop");
  AG.attach = AG.attach || [];
  const tray = h("div", { class: "attach-tray" });
  const drawTray = () => { tray.hidden = !AG.attach.length; tray.replaceChildren(...AG.attach.map((x, i) => h("div", { class: "attach" },
    h("img", { src: x.thumb, alt: "", title: x.name }), x.kind === "video" ? h("span", { class: "attach-len" }, "▶ " + Math.round(x.dur) + " s") : null,
    h("button", { class: "attach-x", title: "Remove", onclick: () => { AG.attach.splice(i, 1); drawTray(); } }, "✕")))); };
  const isVideo = (f) => /^video\//.test(f.type) || /\.(mp4|mov|m4v|webm|avi|mkv)$/i.test(f.name || "");
  const addFiles = async (files) => {
    for (const f of files) {
      if (AG.attach.length >= 8) break;
      if (isVideo(f)) {
        if (AG.attach.filter((x) => x.kind === "video").length >= 2) { toast("Two videos per order at most.", true); continue; }
        if (!nodeReq()) { toast("Videos work inside After Effects.", true); continue; }
        toast("Reading the video…");
        try { AG.attach.push(await readVideo(f)); } catch (e) { toast("Could not read " + (f.name || "the video") + ": " + e.message, true); }
      } else if (/^image\//.test(f.type)) { try { AG.attach.push(await readImage(f)); } catch (e) { toast("Could not read " + (f.name || "the image"), true); } }
    }
    drawTray();
  };
  const picker = h("input", { type: "file", accept: "image/*,video/*", multiple: true, style: "display:none", onchange: (e) => { addFiles([...e.target.files]); e.target.value = ""; } });
  const addBtn = h("button", { class: "chip ghost", title: "Add images or a video to the order (or paste an image with Ctrl+V, or drop files here)", onclick: () => picker.click() }, "+ Image / video");
  input.addEventListener("paste", (e) => { const fs = [...(e.clipboardData ? e.clipboardData.items : [])].filter((x) => x.kind === "file").map((x) => x.getAsFile()).filter(Boolean); if (fs.length) { e.preventDefault(); addFiles(fs); } });
  wrap.addEventListener("dragover", (e) => { e.preventDefault(); wrap.classList.add("dropping"); });
  wrap.addEventListener("dragleave", () => wrap.classList.remove("dropping"));
  wrap.addEventListener("drop", (e) => { e.preventDefault(); wrap.classList.remove("dropping"); addFiles([...e.dataTransfer.files]); });
  const go = async () => {
    const v = input.value.trim() || (AG.attach.length ? (AG.attach.some((x) => x.kind === "video") ? "Look at the attached video." : "Look at the attached image(s).") : ""); if (!v) return;
    if (/^\/?(reconnect|reconectar)[.!]?$/i.test(v)) {   // handled here, not by Claude: works even while an order is stuck
      input.value = ""; push("you", v); const r = await reconnectAE(); push(r.ok ? "done" : "error", r.msg); return;
    }
    if (AG.proc) return; input.value = ""; const imgs = AG.attach.splice(0); drawTray(); runAgent(v, imgs);
  };
  input.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); go(); } });
  const chip = (key, label) => h("button", { class: "chip" + (AG.ctx[key] ? " on" : ""), title: `Send the ${label.toLowerCase()} with the order`,
    onclick: (e) => { AG.ctx[key] = !AG.ctx[key]; store.set("agentCtx", AG.ctx); e.currentTarget.classList.toggle("on", AG.ctx[key]); } }, label);
  const templates = h("div", { class: "chips" }, h("span", { class: "dim" }, "Try:"), ...TEMPLATES.map(([label, text]) => h("button", { class: "chip ghost", title: text, onclick: () => { input.value = text; input.focus(); } }, label)));
  const convList = h("div", { class: "conv-list", hidden: true });
  const convBtn = h("button", { class: "btn ghost", title: "Open an older conversation of this project (or brand)", onclick: () => {
    convList.hidden = !convList.hidden; if (!convList.hidden) convList.replaceChildren(h("b", { class: "conv-title" }, "Older conversations"), ...conversationsList(() => { convList.hidden = true; agent.render(); })); } }, "Open old conversation");
  const newBtn = h("button", { class: "btn ghost", title: "Start a new conversation (this one stays in the project's list)", onclick: () => {
    if (AG.proc) return; setSession(null); AG.log = []; saveLog(); agent.draw(); } }, "+ New conversation");
  const ruleCard = (m) => {
    const b = activeBrand();
    const btn = (where, label, tip, off) => h("button", { class: "chip" + (m.state === where ? " on" : ""), title: tip, disabled: !!off, onclick: () => keepRule(m, where) }, label);
    return h("div", { class: "msg rule" + (m.state ? " saved" : "") },
      h("div", {}, h("span", { class: "tag", style: "color:var(--pine);background:var(--spark);border-radius:3px;padding:0 5px;font-size:10px;font-weight:700;text-transform:uppercase" }, m.rule.category), " ", m.rule.rule),
      m.rule.why ? h("div", { class: "why" }, m.rule.why) : null,
      m.state ? h("div", { class: "dim" }, m.state === "dismissed" ? "Not kept." : `Kept in the ${m.state} rules.`) :
        h("div", { class: "chips" }, h("span", { class: "dim" }, "Keep as a rule:"),
          btn("brand", b ? b.name : "Brand", b ? `Add to ${b.name}'s rules` : "Activate a brand first", !b),
          btn("general", "General", "A rule for every brand: CONTRIBUTING §9 (Full mode)"),
          h("button", { class: "chip ghost", onclick: () => { m.state = "dismissed"; saveLog(); agent.draw(); } }, "Dismiss")));
  };
  agent.draw = () => {
    syncLog();   // the chat of the folder the agent works in now
    logEl.hidden = !AG.log.length && !AG.proc;   // no empty box: the conversation appears with the first order
    templates.hidden = AG.log.length > 0;
    input.placeholder = AG.log.some((m) => m.role === "you") ? "" : PLACEHOLDER;   // the example goes once the conversation starts
    wrap.classList.toggle("talking", AG.log.length > 0);   // during a conversation the log gets the room, the field shrinks
    // the agent's steps (tools it ran) fold into one line per run of steps; a click opens them
    const items = [];
    for (let i = 0; i < AG.log.length; i++) {
      const m = AG.log[i];
      if (m.role !== "step") { items.push(m.role === "rule" ? ruleCard(m) : m.role === "media" ? mediaCard(m) : h("div", { class: "msg " + m.role }, m.text,
        m.images && m.images.length ? h("div", { class: "msg-images" }, ...m.images.map((src, k) => h("img", { src, alt: "", title: m.files && m.files[k] ? "Open " + m.files[k] : "",
          onclick: () => { if (m.files && m.files[k]) call("mdna_open", m.files[k]); } }))) : null)); continue; }
      let j = i; while (j + 1 < AG.log.length && AG.log[j + 1].role === "step") j++;
      const run = AG.log.slice(i, j + 1), key = i;
      const open = AG.openSteps && AG.openSteps.has(key);
      items.push(h("button", { class: "msg step steps-fold", title: open ? "Hide the steps" : "Show what the agent ran",
        onclick: () => { AG.openSteps = AG.openSteps || new Set(); open ? AG.openSteps.delete(key) : AG.openSteps.add(key); agent.draw(); } },
        (open ? "▾ " : "▸ ") + run.length + (run.length === 1 ? " step" : " steps")));
      if (open) for (const s of run) items.push(h("div", { class: "msg step" }, "· " + s.text));
      i = j;
    }
    logEl.replaceChildren(...items);
    if (AG.proc) logEl.append(h("div", { class: "msg working" }, loadingLabel("Working…", 18)));   // the DNA helix (app.js)
    logEl.scrollTop = logEl.scrollHeight;
    send.hidden = !!AG.proc; stop.hidden = !AG.proc; input.disabled = !!AG.proc || AG.logged === false;
  };
  const sid = sessionNow();
  if (AG.logged === false) wrap.append(h("div", { class: "conn" }, h("b", {}, "Connect Claude to start"),
    h("span", { class: "dim" }, "One sign-in with your Claude account, once per computer."),
    h("button", { class: "solid apply big", onclick: () => agent.showSetup() }, "Connect Claude")));
  wrap.classList.add("chat");
  drawTray();
  wrap.append(logEl, tray, input, picker,
    h("div", { class: "send-row" }, h("div", { class: "chips", title: "What the agent gets with your order (the repo's rules and the library always go)" },
      h("span", { class: "dim" }, "With:"), chip("brand", "Brand"), chip("comp", "Comp"), chip("selection", "Selection"), addBtn), send, stop),
    templates,
    convList,
    h("div", { class: "chat-tools" },
      newBtn, convBtn,
      h("button", { class: "btn ghost", title: "Continue this conversation in the Claude app (Code tab)", disabled: scope().kind === "repo" && !sid, onclick: () => openInClaudeApp(sessionNow()) }, sid ? "Open in Claude app" : "Start in Claude app"),
      h("button", { class: "btn ghost", title: "After Effects not answering? Restart the link the agent uses (you can also type reconnect)",
        onclick: async () => { const r = await reconnectAE(); push(r.ok ? "hint" : "error", r.msg); } }, "↻ Reconnect AE")));
  agent.draw();
  return wrap;
}
// The conversations of the folder the agent works in (the project, else the brand), newest first: one click continues it
function conversationsList(onPick) {
  const sc = scope(), sid = sessionNow();
  const known = new Map(((sc.owner && sc.owner.sessions) || []).map((s) => [s.id, s]));
  const rows = (nodeReq() ? recentSessions(sc.dir) : []).filter((s) => s.id !== sid);   // the one open now is not "old"
  if (!rows.length) return [h("div", { class: "dim" }, "No older conversations in this folder.")];
  return rows.map((s) => h("button", { class: "session-row" + (s.id === sid ? " on" : ""), title: s.id, onclick: () => {
      setSession(s.id, s.title); AG.log = [{ role: "hint", text: `Continuing “${(known.get(s.id) || s).title}”. Earlier messages are in the Claude app.` }]; saveLog();
      toast("Continuing that conversation."); onPick(); } },
    h("span", {}, (known.get(s.id) || s).title), h("em", { class: "dim" }, new Date(s.mtime).toLocaleDateString())));
}

// ---------- Library: Styles, Techniques and the Kit, as guides the agent applies ----------
function libItems() {
  const q = AG.libQ;
  if (AG.libKind === "kit") return (S.kitFamilies || []).filter((f) => !q || (f.name + " " + f.category + " " + f.desc + " " + f.members.map((m) => m.name + " " + m.use).join(" ")).toLowerCase().includes(q)).map((f) => {
    const variants = f.members.map((k) => {
      const base = `library/gifs/kit-${k.kind}/${slug(k.name)}`;
      return { name: k.name, desc: k.use, how: "MCP " + k.call, thumb: asset(base + "_md.png"), img: asset(base + ".gif"),
        order: `Add the ${k.name} (${f.name.toLowerCase()}, ${k.group.toLowerCase()}) from the Motion DNA kit to the open comp at the playhead (${k.call}), in the brand's colours if a brand is set. Then render a frame and tell me what you did.` };
    });
    return Object.assign({}, variants[0], { key: "kit/" + f.name, name: f.name, sub: f.category + " · " + (variants.length > 1 ? variants.length + " variants" : "1 piece"), family: f.desc, variants });
  });
  if (AG.libKind === "create") return (S.create || []).filter((x) => !q || (x.name + " " + x.sub + " " + x.desc).toLowerCase().includes(q)).map((x) => ({
    key: "create/" + x.name, name: x.name, sub: x.sub, desc: x.desc, thumb: x.thumb ? asset(x.thumb) : "", img: asset(x.img), order: x.order }));
  if (AG.libKind === "styles") return S.packs.filter((pk) => !q || (pk.name + " " + pk.desc + " " + (pk.tones || []).join(" ")).toLowerCase().includes(q)).map((pk) => ({
    key: "style/" + pk.name, name: pk.name, sub: `${pk.energy}${pk.energy_range ? " " + pk.energy_range.join("–") : ""}`, desc: pk.desc,
    thumb: asset(`library/packs/${pk.slug}_md.png`), img: asset(`library/packs/${pk.slug}.gif`),
    order: `Animate the selected layers (every layer of the open comp if none are selected) in the ${pk.name} style (${pk.desc.replace(/\.$/, "")}). Layers that already move keep their animation and get the style's curve and timing; the others get the move of their role. Then render a frame and tell me what you did.` }));
  return S.techniques.filter((t) => !q || (t.name + " " + t.what).toLowerCase().includes(q)).map((t) => {
    const s = slug(t.name);
    return { key: "technique/" + t.name, name: t.name, sub: "technique", desc: t.what, how: t.how,
      thumb: asset(`library/techniques/${s}_card.png`), fallback: asset(`library/techniques/${s}_md.png`),
      img: S.techClips && S.techClips.has(s) ? asset(`library/techniques/${s}.webm`) : asset(`library/techniques/${s}.png`),   // its moving example when it has one
      order: `${t.ask} Use the Motion DNA technique "${t.name}"${t.tool ? ` (MCP tool: ${t.tool})` : ""}. If the layers already have animation, build on it instead of replacing it.` };
  });
}
// The big preview opens only on a click: leaving the Library (another section, or Chat) closes it, and it stays closed
// when you come back until you pick a card again.
function closeLibPreview() {
  AG.libSel = null;
  for (const d of document.querySelectorAll("#sec-agent .lib-detail")) d.hidden = true;
  for (const c of document.querySelectorAll("#sec-agent .lib-grid .card.sel")) c.classList.remove("sel");
}
document.addEventListener("click", (e) => { const b = e.target.closest("#tabs button"); if (b && b.dataset.sec !== "agent") closeLibPreview(); }, true);

function libraryView() {
  const wrap = h("div", { class: "stack" });
  const detail = h("div", { class: "lib-detail", hidden: true }), grid = h("div", { class: "lib-grid" });
  const show = (it, vi) => {
    AG.libSel = it.key;
    detail.hidden = false;
    // a kit family: the chosen variant plays at its own size (small, never stretched), the others are text chips
    const v = it.variants ? it.variants[Math.min(vi || 0, it.variants.length - 1)] : it;
    const chips = it.variants && it.variants.length > 1 ? h("div", { class: "lib-variants" }, ...it.variants.map((x, i) =>
      h("button", { class: "chip" + (x === v ? " on" : ""), title: x.desc, onclick: () => show(it, i) }, x.name))) : null;
    // a clip plays over its still, and shows only once it has really played (shown in app.js): no black while it loads
    const cls = "lib-clip" + (/^Carousel/.test(v.sub || it.sub || "") ? " post" : "");
    let media;
    if (/\.webm$/.test(v.img || "")) {
      const vid = clip(v.img, { class: cls + " lib-play" });
      media = v.thumb ? h("div", { class: "lib-stage" }, h("img", { class: cls, src: v.thumb, alt: "" }), vid) : vid;
      if (v.thumb) shown(vid, () => vid.classList.add("on")); else vid.classList.add("on");
    } else media = safeImg([v.img, v.thumb, v.fallback], v.name, it.variants ? { class: "small" } : {});
    for (const old of detail.querySelectorAll("video")) { old.pause(); old.removeAttribute("src"); old.load(); }   // one decoder at a time
    detail.replaceChildren(...kids(media,
      h("b", {}, it.variants ? it.name + (it.variants.length > 1 ? " · " + v.name : "") : it.name), it.family ? h("p", { class: "dim" }, it.family) : null, chips,
      h("p", {}, v.desc), v.how ? h("p", { class: "dim" }, "Under the hood: " + v.how) : null,
      h("div", { class: "order" }, v.order),
      h("div", { class: "crow" },
        h("button", { class: "solid apply", title: "Put this order in the chat (edit it, then send)", onclick: () => { AG.pending = v.order; AG.tab = "chat"; store.set("agentTab", "chat"); agent.render(); } }, "Use in chat"),
        h("button", { class: "btn", title: "Copy the order (for Claude Code or the Claude app)", onclick: () => { navigator.clipboard.writeText(v.order); toast("Order copied."); } }, "Copy order"))));
    for (const c of grid.children) c.classList.toggle("sel", c.dataset.key === it.key);
  };
  const energyNote = h("div", { class: "note dim", style: "padding:0" }, "The numbers under each style are its energy: 1 calm · 2 soft · 3 medium · 4 dynamic · 5 explosive. \"Dynamic 4–5\" moves between 4 and 5.");
  const draw = () => {
    energyNote.hidden = AG.libKind !== "styles";
    const items = libItems();
    grid.replaceChildren(...items.map((it) => {
      const img = safeImg([it.thumb, it.fallback], it.name, { loading: "lazy" });
      const c = h("button", { class: "card" + (AG.libSel === it.key ? " sel" : ""), title: it.desc }, h("span", { class: "thumb" }, img), h("span", { class: "label" }, it.name), AG.libKind !== "techniques" ? h("span", { class: "label dim" }, it.sub) : null);   // a technique's card says its name; "technique" under each one says nothing
      c.dataset.key = it.key;
      if (/^Carousel/.test(it.sub || "")) c.classList.add("tall");   // a 4:5 post: a 4:5 card, shown whole
      else if (AG.libKind === "create") c.classList.add("fit");   // square or wide clips: shown whole, never cropped
      if (AG.libKind !== "techniques" || /\.webm$/.test(it.img || "")) hoverPlay(c, img, it.img);
      c.onclick = () => show(it);
      return c;
    }));
    const sel = items.find((x) => x.key === AG.libSel); if (sel) show(sel); else detail.hidden = true;
  };
  const kind = h("div", { class: "seg" }, ...[["styles", "Styles"], ["techniques", "Techniques"], ["kit", "Kit"], ["create", "Web Motion"]].map(([k, l]) => h("button", { class: AG.libKind === k ? "on" : "",
    onclick: (e) => { AG.libKind = k; store.set("agentLib", k); AG.libSel = null; for (const b of kind.children) b.classList.toggle("on", b === e.currentTarget); draw(); } }, l)));
  const search = h("input", { class: "field", type: "search", placeholder: "Search styles, techniques, the kit and Web Motion", value: AG.libQ, oninput: (e) => { AG.libQ = e.target.value.toLowerCase(); draw(); } });
  wrap.append(kind, h("div", { class: "note", style: "padding:0" }, "A guide to what the agent can do for you: pick one, read what it does, then send its order to the agent (or copy it into Claude Code). The agent applies it to your comps."),
    energyNote, search, detail, grid);
  draw();
  return wrap;
}

// ---------- Project: a folder per piece, with its brand and its conversation ----------
// ---------- Project: the first section (step 1) ----------
// Set up once, then move left to right: 1 connect Claude and the apps, 2 the project folder (brief, footage, AE file,
// renders, its conversation and rules). Then Behaviors, Curves, Brands and the Agent.
function goSection(sec) { S.sec = sec; store.set("section", sec); showSection(); }
function projectSection() {
  const sec = $("#sec-project"); if (!sec) return;
  const connected = AG.logged === true;
  const connBox = h("div", { class: "card-box setup" });
  const conn = h("details", { class: "controls step" },
    h("summary", {}, h("span", { class: "stepn" }, "1"), "Connect Claude and your apps",
      h("span", { class: "fsum" }, AG.logged === true ? "Claude connected" : AG.logged === false ? "Claude not connected" : loadingLabel("checking…", 12))), connBox);
  conn.open = AG.connectOpen || AG.logged === false;
  conn.addEventListener("toggle", () => { AG.connectOpen = conn.open; if (conn.open && AG.node) showSetup(connBox); });
  if (AG.node) { if (conn.open) showSetup(connBox); }
  else connBox.append(h("span", { class: "dim" }, IN_AE ? "Node.js is not enabled in this panel yet: close and reopen the panel." : "Connecting runs inside After Effects."));
  const proj = h("details", { class: "controls step" },
    h("summary", {}, h("span", { class: "stepn" }, "2"), "Project folder", h("span", { class: "fsum" }, PJ ? PJ.p.name : "none yet")), projectView());
  proj.open = AG.projOpen !== undefined ? AG.projOpen : connected;
  proj.addEventListener("toggle", () => { AG.projOpen = proj.open; });
  sec.replaceChildren(
    h("div", { class: "kit-top" }, h("span", { class: "kit-title" }, "Project")),
    conn, proj);
}

function projectView() {
  const wrap = h("div", { class: "stack" });
  if (!PJ) {
    const name = h("input", { class: "field", placeholder: "Project name (e.g. Acme launch film)" });
    const bx = brandOf(activeSlug());   // a video of the active brand goes inside the brand's folder by default
    let parent = bx && bx.dir && bx.where !== "template" ? bx.dir + "/projects" : store.get("projectParent", ""); const parentTxt = h("span", { class: "dim" }, parent || "Pick where to create it…");
    const pick = h("button", { class: "btn", onclick: async () => { const f = await pickFolder("Where should the project folder go?", parent); if (f) { parent = f; store.set("projectParent", f); parentTxt.textContent = f; } } }, "Choose folder…");
    const brandSel = h("select", { class: "field" }, [h("option", { value: "" }, "Brand (optional)"), ...BRANDS.map((x) => h("option", { value: x.b.slug, selected: x.b.slug === activeSlug() }, x.b.name))]);
    // 08_Claude is always made: the project's conversation is kept there
    const tick = ([f, what]) => h("input", Object.assign({ type: "checkbox", checked: true, value: f, title: what }, /claude$/i.test(f) ? { disabled: true } : {}));
    const checks = PROJECT_FOLDERS.map(tick), binChecks = AE_BINS.map(tick);
    const picked = (list, boxes) => list.filter((x, i) => boxes[i].checked);
    const saveAep = h("input", { type: "checkbox", checked: true });
    const create = async () => {
      const nm = name.value.trim(); if (!nm) return name.focus();
      if (!parent) return toast("Choose where to create the project first.", true);
      if (/\/projects$/.test(parent)) await call("mdna_write_file", { path: parent + "/.keep", text: "" });   // makes the folder
      const sl = slugify(nm), dirs = picked(PROJECT_FOLDERS, checks), binsOn = picked(AE_BINS, binChecks);
      const folders = dirs.map((x) => x[0]), bins = binsOn.map((x) => x[0]);
      const p = { name: nm, slug: sl, created: today(), by: whoAmI(), brand: brandSel.value || null, folders, bins, sessions: [], session: null, rules: [], removed: [], motion_dna: S.root };
      const claude = `# ${nm} · a Motion DNA project\n\nMotion DNA (the motion library for After Effects, its tools and rules) lives in \`${S.root}\`: read its CLAUDE.md first.\n` +
        `The \`motion-dna\` MCP server is registered in this folder's .mcp.json (approve it once).\n\n` +
        (p.brand ? `Brand: **${brandSel.selectedOptions[0].textContent}** (slug \`${p.brand}\`). Read it with \`get_brand\` before animating, and save every review note with \`add_brand_note\`.\n\n` : "") +
        `Project rules and the conversation history are in \`motion-dna.project.json\`.\n\n` +
        `## Folders on disk (paired with the project's Drive folder)\n${dirs.map(([f, w]) => `- \`${f}\`: ${w}`).join("\n")}\n\n` +
        `## Bins in the After Effects project\n${binsOn.map(([f, w]) => `- \`${f}\`: ${w}`).join("\n")}\n\n` +
        `Put every file you make or download in its folder on disk, and every item you import or build in its bin; never in the ` +
        `Motion DNA repo. Ask before any paid generation.\n`;
      const mcp = JSON.stringify({ mcpServers: { "motion-dna": { command: pyExe(), args: [S.root + "/tools/mcp/ss_motion_mcp.py"] } } }, null, 1) + "\n";
      const r = await call("mdna_project_new", { parent, name: nm, slug: sl, folders, bins, saveAep: saveAep.checked, text: JSON.stringify(p, null, 1) + "\n", claude, mcp });
      if (String(r).startsWith("ERR")) return report(r);
      const res = parse(r); PJ = { dir: res.dir, p };
      if (p.brand) {
        setActive(p.brand);
        const bx2 = brandOf(p.brand);   // the brand lists its videos
        if (bx2) { bx2.b.projects = bx2.b.projects || []; bx2.b.projects.push({ name: nm, path: res.dir, date: today() }); await saveBrand(bx2); }
      }
      toast(`Project created in ${res.dir}` + (res.bins ? `, with ${res.bins} bins in the After Effects project` : "") + (res.aep ? ", and the After Effects project saved there." : "."));
      agent.render();
    };
    const openExisting = async () => {
      const f = await pickFolder("Open a Motion DNA project folder", store.get("projectParent", "")); if (!f) return;
      const r = await call("mdna_project_find", f);
      if (!r || r === "null") return toast("No motion-dna.project.json in that folder.", true);
      PJ = parse(r); PJ.p.sessions = PJ.p.sessions || []; PJ.p.rules = PJ.p.rules || [];
      if (PJ.p.brand && brandOf(PJ.p.brand)) setActive(PJ.p.brand);
      toast(`${PJ.p.name} is the current project` + (PJ.p.aep ? "" : ". Save your After Effects project inside its folder so it opens with it next time."));
      agent.render();
    };
    wrap.append(h("div", { class: "note", style: "padding:0" }, "One folder per piece: footage, AE file, renders and its own Claude conversation."),
      h("div", { class: "saveform" }, h("b", {}, "New project"), name, h("div", { class: "crow" }, pick, parentTxt), brandSel,
        h("div", { class: "subhead", style: "margin:0" }, "Folders on your computer"), h("div", { class: "folders" }, ...checks.map((c) => h("label", { title: c.title }, c, c.value))),
        h("div", { class: "subhead", style: "margin:0" }, "Bins in After Effects"), h("div", { class: "folders" }, ...binChecks.map((c) => h("label", { title: c.title }, c, c.value))),
        h("label", {}, saveAep, " Save the open AE project in it"),
        h("div", { class: "row" }, h("button", { class: "solid apply", onclick: create }, "Create project"))),
      h("button", { class: "btn", onclick: openExisting }, "Open an existing project folder…"));
    return wrap;
  }
  const p = PJ.p;
  const brandSel = h("select", { class: "field", onchange: (e) => { p.brand = e.target.value || null; if (p.brand) setActive(p.brand); saveProjectQuiet(); } },
    [h("option", { value: "" }, "No brand"), ...BRANDS.map((x) => h("option", { value: x.b.slug, selected: x.b.slug === p.brand }, x.b.name))]);
  wrap.append(
    h("div", { class: "card-box" }, h("div", { class: "kit-top" }, h("b", { class: "kit-title" }, p.name),
        h("button", { class: "btn", title: "Open the folder", onclick: () => call("mdna_open", PJ.dir) }, "Folder"),
        h("button", { class: "btn ghost", title: "Stop using this project here (nothing is deleted)", onclick: () => { PJ = null; agent.render(); } }, "Close")),
      h("span", { class: "dim" }, PJ.dir), h("div", { class: "ctl wide" }, h("label", {}, "Brand"), brandSel)));
  return wrap;
}

// The conversation of the current scope (a video or a brand): one per folder, controllable from the Claude app
function conversationCard() {
  const sc = scope(), sid = sessionNow();
  if (sc.kind === "repo") return h("div", { class: "card-box conv" }, h("span", { class: "dim" }, "Activate a brand or open a project: each one gets its own conversation."));
  const known = new Map(((sc.owner && sc.owner.sessions) || []).map((s) => [s.id, s]));
  const rows = recentSessions(sc.dir).map((s) => h("div", { class: "session-row" + (s.id === sid ? " on" : ""), title: s.id, onclick: () => {
      setSession(s.id, s.title); AG.log = [{ role: "hint", text: `Continuing “${(known.get(s.id) || s).title}”. Earlier messages are in the Claude app.` }]; saveLog();
      toast(`This is now the ${sc.kind === "brand" ? "brand's" : "video's"} conversation.`); agent.render(); if (typeof brands === "function" && brands.render) brands.render(); } },
    h("span", {}, (known.get(s.id) || s).title), h("em", { class: "dim" }, new Date(s.mtime).toLocaleDateString())));
  return h("div", { class: "card-box conv" },
    h("span", {}, sid ? "One conversation for this " + (sc.kind === "brand" ? "brand" : "video") + ". Continue it here or in the Claude app (it is in its sidebar after you open it once)." :
      "No conversation yet. Start it here with a first order, or open it straight in the Claude app."),
    h("div", { class: "crow" },
      h("button", { class: "solid apply", title: "Open this conversation in the Claude app (Code tab)", onclick: () => openInClaudeApp(sid) }, sid ? "Open in Claude app" : "Start in Claude app"),
      h("button", { class: "btn", disabled: !sid, title: "Continue it in a terminal", onclick: () => { navigator.clipboard.writeText(resumeCommand(sid)); toast("Command copied: paste it in a terminal."); } }, "Copy terminal command")),
    sid ? h("span", { class: "dim" }, "Conversation ", h("code", {}, sid.slice(0, 8)), ` · folder ${sc.dir}`) : h("span", { class: "dim" }, `Folder: ${sc.dir}`),
    rows.length > 1 || (rows.length && rows[0].id !== sid) ? h("details", {}, h("summary", { class: "dim" }, "Other conversations in this folder"), ...rows) : null);
}

// Setup: one clear step to connect Claude (a sign-in window, then it turns green by itself); Figma, Krea, Flora and
// Codex are optional; Update pulls the new version; the manual commands only show under "Having trouble?".
function openTerminal(args) {   // a visible terminal window running Claude Code with these arguments
  const cp = nodeReq()("child_process"), exe = AG.exe;
  if (process.platform === "win32") cp.exec(`start "Claude" cmd /k ""${exe}" ${args}"`, { windowsHide: false });
  else macTerminal(`"${exe}" ${args}`);
}
function runInWindow(args) {   // Figma's sign-in needs a real terminal: a small window that closes when it is done
  const cp = nodeReq()("child_process"), exe = AG.exe;
  if (process.platform === "win32") cp.exec(`start "Connecting Figma" /min cmd /c ""${exe}" ${args}"`, { windowsHide: false });
  else macTerminal(`"${exe}" ${args}; exit`);
}
function waitForService(name, onDone) {   // checks every 6 s for 4 minutes after the permission page opens
  AG.waits = AG.waits || {}; AG.waits[name] = { until: Date.now() + 240000, onDone };
  if (AG.waitTimer) return;
  let busy = false;
  AG.waitTimer = setInterval(async () => {   // one poller for all of them; a tick is skipped while the last check runs
    if (busy) return;
    const names = Object.keys(AG.waits).filter((n) => AG.waits[n] && AG.waits[n].until > Date.now());
    if (!names.length) { clearInterval(AG.waitTimer); AG.waitTimer = null; return; }
    busy = true;
    try {
      await mcpList(true);
      for (const n of names) {
        const st = await svcStatus(n);
        if (st !== "connected") continue;
        const w = AG.waits[n]; AG.waits[n] = null; AG.svc[n] = st; AG.svcAt = AG.svcAt || {}; AG.svcAt[n] = Date.now();
        if (n === "figma") { AG.figma = st; setDot("st-figma", true, "Figma: connected"); }
        toast(SVC[n].label + " is connected."); w.onDone();
      }
    } finally { busy = false; }
  }, 6000);
}
// One click: the browser opens the service's own permission page (nothing to type); the sheet turns green by itself.
// With no server for it yet, it adds the service's official MCP first.
async function connectService(name, redraw) {
  const go = (server) => { runInWindow(`mcp login "${server}"`); toast(`Your browser opens ${SVC[name].label}: press Allow. This turns green by itself.`); waitForService(name, redraw); };
  AG.connecting = AG.connecting || {}; if (AG.connecting[name]) return toast("Still checking " + SVC[name].label + ", one moment…");   // the read below takes a few seconds: a second click must not start a second flow
  AG.connecting[name] = true; toast("Checking " + SVC[name].label + "…");
  let st;   // a fresh read first: never add a second server next to a connector that already exists
  try {
    st = await confirmStatus(name, await svcStatus(name, true));   // that bad first read made "missing" look true and the panel added a second server
  } finally { AG.connecting[name] = false; }
  if (st === "unknown") return toast("Could not read the connectors (is Claude Code reachable?). Press Check again, or use the commands under Having trouble.", true);   // never add a server blind
  if (st === "connected") {
    if (name === "figma") { AG.figma = st; setDot("st-figma", true, "Figma: connected"); } else { AG.svc = AG.svc || {}; AG.svc[name] = st; AG.svcAt = AG.svcAt || {}; AG.svcAt[name] = Date.now(); }
    toast(SVC[name].label + " is connected."); return redraw();
  }
  if (st === "auth" && AG.server && AG.server[name]) return go(AG.server[name]);   // only a server that exists and needs its login; "missing" adds it
  nodeReq()("child_process").execFile(AG.exe, ["mcp", "add", "--scope", "user", "--transport", "http", name, SVC[name].url],
    { windowsHide: true, timeout: 30000 }, (err, out, er) => {
      const msg = clean(String(er || "") + String(out || "")).trim();
      if (err && !/already exists/i.test(msg)) return toast("Could not add " + SVC[name].label + ": " + (msg.split("\n").pop() || err.message), true);   // never open a login for a server that was not added
      AG.server = AG.server || {}; AG.server[name] = name; go(name);
    });
}
function connectFigma(redraw) { connectService("figma", redraw); }

// Codex (optional): the same Motion DNA tools from OpenAI's Codex, signed in with ChatGPT
function findCodex() {
  const req = nodeReq(); if (!req) return null;
  const fs = req("fs"), path = req("path"), os = req("os"), cp = req("child_process");
  const cands = process.platform === "win32" ? [path.join(process.env.APPDATA || path.join(os.homedir(), "AppData", "Roaming"), "npm", "codex.cmd")] : ["/opt/homebrew/bin/codex", "/usr/local/bin/codex", path.join(os.homedir(), ".npm-global", "bin", "codex")];
  for (const c of cands) if (fs.existsSync(c)) return c;
  // the Codex desktop app brings its own CLI (same ChatGPT sign-in, same ~/.codex/config.toml): on Windows a copy in
  // %LOCALAPPDATA%\OpenAI\Codex\bin\<build>\codex.exe (the newest build wins), on macOS inside Codex.app
  if (process.platform === "win32") {
    const bin = path.join(process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local"), "OpenAI", "Codex", "bin");
    try {
      const exes = fs.readdirSync(bin).map((d) => path.join(bin, d, "codex.exe")).filter((p) => fs.existsSync(p))
        .sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs);
      if (exes.length) return exes[0];
    } catch (e) {}
  } else {
    for (const app of ["/Applications/Codex.app", path.join(os.homedir(), "Applications", "Codex.app")])
      for (const c of [app + "/Contents/Resources/codex", app + "/Contents/MacOS/codex"]) if (fs.existsSync(c)) return c;
  }
  try { const out = cp.execSync(process.platform === "win32" ? "where codex" : "command -v codex", { encoding: "utf8", windowsHide: true, timeout: 5000 }); const ls = out.split(/\r?\n/).map((l) => l.trim()).filter(Boolean); const first = process.platform === "win32" ? ls.find((l) => /\.(cmd|exe)$/i.test(l)) : ls[0]; if (first) return first; } catch (e) {}
  return null;
}
function runCodex(args) {   // a promise of {err, out}; a .cmd runs through cmd.exe with each argument quoted (spaces in paths)
  return new Promise((resolve) => {
    const cp = nodeReq()("child_process"), done = (err, out, er) => resolve({ err, out: String(out || "") + String(er || "") });
    try {
      if (/\.cmd$/i.test(AG.codex)) {
        const q = (a) => '"' + String(a).replace(/"/g, '""') + '"';
        cp.execFile(process.env.ComSpec || "cmd.exe", ["/d", "/s", "/c", '"' + [AG.codex].concat(args).map(q).join(" ") + '"'],
          { timeout: 30000, windowsHide: true, windowsVerbatimArguments: true }, done);
      } else cp.execFile(AG.codex, args, { timeout: 30000, windowsHide: true }, done);
    } catch (e) { resolve({ err: e, out: "" }); }
  });
}
async function codexStatus() {   // { found, logged, mcp }
  AG.codex = AG.codex || findCodex(); if (!AG.codex) return { found: false };
  const [l, m] = await Promise.all([runCodex(["login", "status"]), runCodex(["mcp", "list"])]);
  return { found: true, logged: /logged in/i.test(l.out) && !/not logged/i.test(l.out), mcp: /(^|\s)motion-dna(\s|$)/m.test(m.out) };
}
function codexWindow(args, title) {   // a visible terminal running codex (its sign-in opens the browser)
  const cp = nodeReq()("child_process");
  if (process.platform === "win32") cp.exec(`start "${title}" cmd /k ""${AG.codex}" ${args}"`, { windowsHide: false });
  else macTerminal(`"${AG.codex}" ${args}`);
}
function addMotionDnaToCodex(redraw) {
  const py = pyExe(), server = (S.root || ".") + "/tools/mcp/ss_motion_mcp.py";
  runCodex(["mcp", "add", "motion-dna", "--", py, server]).then(async (r) => {
    const ok = !r.err && /(^|\s)motion-dna(\s|$)/m.test((await runCodex(["mcp", "list"])).out);   // trust the list, not the exit code
    toast(ok ? "Motion DNA is in Codex: its tools drive After Effects." : "Codex could not add Motion DNA: " + (r.out.slice(0, 120) || "see codex mcp list"), !ok);
    AG.codexSt = null; redraw();
  });
}

// Update: git pull through setup.py --update (never over local changes), in a visible window; then reload the panel
function repoStatus() {   // { head, when, behind } after a quiet fetch; behind is null when it cannot tell
  return new Promise((resolve) => {
    const cp = nodeReq()("child_process"), git = (a, cb) => cp.execFile("git", ["-C", S.root, ...a], { timeout: 30000, windowsHide: true }, (e, o) => cb(e, String(o || "").trim()));
    if (!S.root) return resolve(null);
    git(["log", "-1", "--format=%h|%cr"], (e, o) => { const [head, when] = (o || "|").split("|");
      git(["fetch", "-q"], () => git(["rev-list", "--count", "HEAD..@{u}"], (e2, n) => resolve({ head, when, behind: e2 ? null : parseInt(n, 10) || 0 }))); });
  });
}
function runUpdate() {
  if (AG.updating && Date.now() - AG.updating < 60000) return toast("The update is already running in its window.");
  AG.updating = Date.now();
  const cp = nodeReq()("child_process");
  if (process.platform === "win32") cp.exec(`start "Motion DNA update" /d "${S.root}" cmd /k ""${pyExe()}" tools\\setup.py --update"`, { windowsHide: false });
  else macTerminal(`cd "${S.root}" && "${pyExe()}" tools/setup.py --update`);
  toast("Updating in a window. When it says done, press Reload panel (or restart After Effects).");
}
function openUrl(url) {   // the default browser
  const cp = nodeReq()("child_process");
  if (process.platform === "win32") cp.exec(`start "" "${url}"`); else cp.execFile("open", [url]);
}
function waitForSignIn(onDone) {   // checks every 4 s for 5 minutes after the sign-in window opens
  clearInterval(AG.signWait); let n = 0;
  AG.signWait = setInterval(async () => {
    if (++n > 75) return clearInterval(AG.signWait);
    if (await authStatus()) { clearInterval(AG.signWait); AG.logged = true; claudeDot(); toast("Claude is connected."); onDone(); }
  }, 4000);
}
function showSetup(setup) {
  setup.hidden = false;
  const runCmd = () => process.platform === "win32" ? `& "${AG.exe}"` : `"${AG.exe}"`;   // PowerShell needs & before a quoted path
  const cmdRow = (cmd) => h("div", { class: "cmdrow" }, h("code", { class: "cmd" }, cmd),
    h("button", { class: "btn", onclick: () => { navigator.clipboard && navigator.clipboard.writeText(cmd); toast("Copied: paste it in " + (process.platform === "win32" ? "PowerShell." : "Terminal.")); } }, "Copy"));
  const close = setup.closest("#sec-project") ? null : h("button", { class: "btn ghost", title: "Close", onclick: () => (setup.hidden = true) }, "✕");
  const redraw = () => showSetup(setup);
  const step = (ok, title, body) => h("div", { class: "conn" + (ok ? " ok" : "") }, h("div", { class: "conn-head" }, h("i", { class: "sdot " + (ok ? "ok" : "") }), h("b", {}, title)), ...kids(body));

  // 1. Claude
  const claude = AG.logged
    ? step(true, "Claude is connected", h("span", { class: "dim" }, "The Agent is ready." + (AG.method === "api_key" ? " (Signed in with an API key: orders bill that key.)" : "")))
    : step(false, "Connect Claude", [
        h("ol", { class: "steps" }, h("li", {}, "Press Connect Claude: a window and your browser open."), h("li", {}, "Sign in with your Claude account."),
          h("li", {}, "If it shows a code, paste it in the window. Done: this turns green by itself.")),
        h("button", { class: "solid apply big", onclick: () => { openTerminal("auth login"); toast("Sign in in your browser…"); waitForSignIn(() => { if (agent.render) agent.render(); if (agent.showSetup) agent.showSetup(); }); } }, "Connect Claude")]);   // stays open: green, and Figma next

  // 2. Figma, Krea, Flora (optional): a button and an Allow in the browser each
  AG.svc = AG.svc || {};
  const blurb = { figma: "Only if you want the agent to animate your Figma frames.", krea: "Generate images and video (Seedance, Kling…) with your Krea account.", flora: "Generate with your Flora workspace and its canvases." };
  const service = (name) => { const st = name === "figma" ? AG.figma : AG.svc[name], lab = SVC[name].label;
    const stray = AG.stray && AG.stray[name] ? h("div", { class: "crow" },
      h("span", { class: "dim" }, "A second “" + name + "” server is asking you to sign in again. It is not needed."),
      h("button", { class: "btn", onclick: () => removeStray(name, async (msg) => { if (msg) toast(msg, true); else toast("Duplicate removed."); await svcStatus(name, true); redraw(); }) }, "Remove duplicate")) : null;
    return st === "connected"
      ? step(true, lab + " is connected", [h("span", { class: "dim" }, name === "figma" ? "Orders can read your Figma files (Full mode)." : "The Agent can generate with " + lab + " (Full mode)."), stray])
      : step(false, lab + " (optional)", [
          h("span", {}, st === "auth" ? lab + " needs your permission again (it asks from time to time)." : blurb[name]),
          h("span", { class: "dim" }, "Press the button and choose Allow in the " + lab + " page that opens. That's it: this turns green by itself."),
          // while its status is still being read, connecting could add a second server next to the account's connector
          h("button", { class: "solid apply big", disabled: !AG.logged || st == null, title: !AG.logged ? "Connect Claude first" : st == null ? "Checking…" : "", onclick: () => connectService(name, redraw) }, st == null && AG.logged ? "Checking…" : "Connect " + lab)]); };
  const figma = service("figma"), krea = service("krea"), flora = service("flora");
  const fig = AG.figma;

  // 3. Codex (optional): the same tools from OpenAI's Codex
  const cx = AG.codexSt;
  const codex = !cx ? step(false, "Codex (optional)", h("span", { class: "dim" }, "Checking Codex…"))
    : !cx.found ? step(false, "Codex (optional)", [h("span", {}, "Use the same Motion DNA tools from OpenAI's Codex."), h("button", { class: "btn", onclick: () => openUrl("https://developers.openai.com/codex/cli") }, "Install Codex")])
    : cx.logged && cx.mcp ? step(true, "Codex is connected", h("span", { class: "dim" }, "Codex has the Motion DNA tools: open After Effects with this panel and ask Codex."))
    : step(false, "Codex (optional)", [h("span", {}, "Use the same Motion DNA tools from OpenAI's Codex."),
        !cx.logged ? h("button", { class: "solid apply big", onclick: () => { codexWindow("login", "Codex sign-in"); toast("Sign in with ChatGPT in your browser, then Check again."); } }, "Sign in to Codex") : null,
        !cx.mcp ? h("button", { class: cx.logged ? "solid apply big" : "btn", onclick: () => addMotionDnaToCodex(redraw) }, "Add Motion DNA to Codex") : null]);

  // 4. Update
  const rs = AG.repoSt;
  const upd = h("div", { class: "conn" + (rs && rs.behind === 0 ? " ok" : "") }, h("div", { class: "conn-head" }, h("i", { class: "sdot " + (rs && rs.behind === 0 ? "ok" : "") }),
      h("b", {}, !rs || rs.behind === null ? "Update" : rs.behind ? `Update available (${rs.behind} new)` : "Motion DNA is up to date")),
    h("span", { class: "dim" }, rs ? `Version ${rs.head} · ${rs.when}` + (rs.behind === null ? " · could not reach GitHub" : "") : "Checking for a new version…"),
    h("div", { class: "crow" }, h("button", { class: rs && rs.behind ? "solid apply" : "btn", onclick: runUpdate }, "Update"), h("button", { class: "btn", onclick: () => location.reload() }, "Reload panel")));

  const trouble = h("details", { class: "trouble" }, h("summary", {}, "Having trouble?"),
    h("span", { class: "dim" }, "Do it yourself in " + (process.platform === "win32" ? "PowerShell" : "Terminal") + ": sign in to Claude"), cmdRow(`${runCmd()} auth login`),
    h("span", { class: "dim" }, "Figma, yourself:"), cmdRow(`${runCmd()} mcp login "${AG.figmaServer || "figma"}"`),
    h("span", { class: "dim" }, "or claude.ai › Settings › Connectors › Figma › Connect."),
    h("span", { class: "dim" }, "Krea or Flora, yourself:"), cmdRow(`${runCmd()} mcp login "${(AG.server && AG.server.krea) || "krea"}"`),
    h("span", { class: "dim" }, "Update, yourself (in the Motion DNA folder):"), cmdRow((process.platform === "win32" ? "python" : "python3") + " tools/setup.py --update"),
    h("span", { class: "dim" }, "Still stuck? Copy what is needed to find out why:"), h("button", { class: "btn", onclick: copyDiagnostics }, "Copy diagnostics"));

  setup.replaceChildren(h("div", { class: "kit-top" }, h("b", { class: "kit-title" }, "Connect"), close), claude, figma, krea, flora, codex, upd,
    h("div", { class: "crow" }, h("button", { class: "btn", onclick: async () => { AG.logged = await authStatus(); AG.figma = await figmaStatus(); for (const n of ["krea", "flora"]) { AG.svc[n] = await confirmStatus(n, await svcStatus(n)); (AG.svcAt = AG.svcAt || {})[n] = Date.now(); } codexDot(AG.codexSt = await codexStatus()); AG.repoSt = await repoStatus(); redraw(); if (agent.draw) agent.draw(); } }, "Check again")), trouble);
  if (fig === undefined) figmaStatus().then((f) => { AG.figma = f; setDot("st-figma", f === "connected", f === "connected" ? "Figma: connected" : "Figma: not connected (optional). Click to connect."); redraw(); });
  for (const n of ["krea", "flora"]) if (AG.svc[n] === undefined) { AG.svc[n] = null; svcStatus(n).then((st) => confirmStatus(n, st)).then((st) => { AG.svc[n] = st; (AG.svcAt = AG.svcAt || {})[n] = Date.now(); redraw(); }); }
  if (!AG.codexSt && !AG.codexBusy) { AG.codexBusy = true; codexStatus().then((c) => { AG.codexSt = c; AG.codexBusy = false; codexDot(c); redraw(); }); }
  if (!AG.repoSt && !AG.repoBusy && nodeReq()) { AG.repoBusy = true; repoStatus().then((r) => { AG.repoSt = r || { head: "?", when: "", behind: null }; AG.repoBusy = false; redraw(); }); }
}
