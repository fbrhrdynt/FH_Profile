// WebAuthn in the browser. The helpers cover browsers without parseRequestOptionsFromJSON.
const base = document.body.dataset.admin;
const csrf = document.body.dataset.csrf;
export const supported = Boolean(window.PublicKeyCredential && navigator.credentials);

const bytes = (s) => Uint8Array.from(atob(s.replaceAll("-", "+").replaceAll("_", "/")), (c) => c.charCodeAt(0));
const text = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
const ids = (list) => list?.map((c) => ({ ...c, id: bytes(c.id) }));

export async function api(path, body) {
  const form = body instanceof FormData;
  const headers = { "X-CSRF-Token": csrf, ...(form ? {} : { "Content-Type": "application/json" }) };
  const r = await fetch(base + path, { method: "POST", headers, body: form ? body : JSON.stringify(body ?? {}) });
  const data = r.headers.get("content-type")?.includes("json") ? await r.json() : {};
  if (!r.ok) throw Object.assign(new Error(data.error ?? `HTTP ${r.status}`), { shown: Boolean(data.error), confirm: r.headers.has("X-Confirm") });
  return data;
}

async function prove(options, extra = {}) {
  const publicKey = { ...options, challenge: bytes(options.challenge), allowCredentials: ids(options.allowCredentials) };
  const c = await navigator.credentials.get({ publicKey, ...extra });
  const r = c.response;
  return {
    id: c.id, rawId: text(c.rawId), type: c.type, clientExtensionResults: c.getClientExtensionResults(),
    response: { clientDataJSON: text(r.clientDataJSON), authenticatorData: text(r.authenticatorData), signature: text(r.signature), userHandle: r.userHandle ? text(r.userHandle) : null },
  };
}

export async function login(extra) {
  const { ceremony, options } = await api("/passkey/login/options");
  return api("/passkey/login", { ceremony, credential: await prove(options, extra) });
}

export async function confirmWithPasskey() {
  const { ceremony, options } = await api("/confirm/options");
  return api("/confirm/passkey", { ceremony, credential: await prove(options) });
}

export async function register() {
  const { ceremony, options } = await api("/passkey/options");
  const publicKey = { ...options, challenge: bytes(options.challenge), user: { ...options.user, id: bytes(options.user.id) }, excludeCredentials: ids(options.excludeCredentials) };
  const c = await navigator.credentials.create({ publicKey });
  const r = c.response;
  const credential = {
    id: c.id, rawId: text(c.rawId), type: c.type, clientExtensionResults: c.getClientExtensionResults(),
    response: { clientDataJSON: text(r.clientDataJSON), attestationObject: text(r.attestationObject), transports: r.getTransports?.() ?? [] },
  };
  return api("/passkey", { ceremony, credential });
}

/** What to tell the person, or nothing when they closed the prompt themselves. */
export function problem(e) {
  if (e.shown) return e.message;
  if (e.name === "NotAllowedError" || e.name === "AbortError") return "";
  if (e.name === "InvalidStateError") return "Perangkat ini sudah punya passkey untuk toko ini.";
  if (e instanceof TypeError) return document.body.dataset.offline;
  return "Passkey belum berhasil. Coba sekali lagi.";
}
