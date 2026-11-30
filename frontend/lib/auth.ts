import { api, setApiUserContext } from "./api";
import { User } from "./types";

const AUTH_KEY = "clipforge.auth.v1";
const ITERATIONS = 120_000;

export type LocalAccount = User & { passwordHash: string };

type AuthStore = {
  version: 1;
  accounts: LocalAccount[];
  currentUserId: string | null;
};

export class AuthError extends Error {}

function emptyStore(): AuthStore {
  return { version: 1, accounts: [], currentUserId: null };
}

function normalizeEmail(value: string): string {
  return (value || "").trim().toLowerCase();
}

function validEmail(value: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
}

function hex(bytes: Uint8Array): string {
  return Array.from(bytes).map((b) => b.toString(16).padStart(2, "0")).join("");
}

function fallbackHash(email: string, password: string): string {
  const input = `clipforge-ai:v1:${email}:${password}`;
  const buckets = [0x9e3779b9, 0x85ebca6b, 0xc2b2ae35, 0x27d4eb2f, 0x165667b1, 0x1b873593, 0x7f4a7c15, 0x632be59b];
  for (let i = 0; i < input.length; i += 1) {
    const code = input.charCodeAt(i);
    const bucket = i % buckets.length;
    buckets[bucket] = Math.imul(buckets[bucket] ^ code, 0x01000193) >>> 0;
  }
  return buckets.map((n) => n.toString(16).padStart(8, "0")).join("");
}

/** Deterministic browser-side verifier. The raw password is never persisted or sent. */
export async function derivePasswordHash(email: string, password: string): Promise<string> {
  const clean = normalizeEmail(email);
  if (typeof crypto === "undefined" || !crypto.subtle) return fallbackHash(clean, password);
  try {
    const encoder = new TextEncoder();
    const saltSource = new Uint8Array(await crypto.subtle.digest("SHA-256", encoder.encode(`clipforge-ai:v1:${clean}`)));
    const salt = saltSource.slice(0, 16);
    const key = await crypto.subtle.importKey("raw", encoder.encode(password), "PBKDF2", false, ["deriveBits"]);
    const bits = await crypto.subtle.deriveBits(
      { name: "PBKDF2", hash: "SHA-256", salt, iterations: ITERATIONS },
      key,
      256,
    );
    return hex(new Uint8Array(bits));
  } catch {
    return fallbackHash(clean, password);
  }
}

function safeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let mismatch = 0;
  for (let i = 0; i < a.length; i += 1) mismatch |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return mismatch === 0;
}

function newId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID().replace(/-/g, "");
  }
  const bytes = new Uint8Array(16);
  if (typeof crypto !== "undefined" && crypto.getRandomValues) crypto.getRandomValues(bytes);
  else for (let i = 0; i < bytes.length; i += 1) bytes[i] = Math.floor(Math.random() * 256);
  return hex(bytes);
}

function readStore(): AuthStore {
  if (typeof window === "undefined") return emptyStore();
  try {
    const raw = window.localStorage.getItem(AUTH_KEY);
    if (!raw) return emptyStore();
    const parsed = JSON.parse(raw) as AuthStore;
    if (!parsed || parsed.version !== 1 || !Array.isArray(parsed.accounts)) return emptyStore();
    const accounts = parsed.accounts.filter(
      (a) => a && typeof a.id === "string" && typeof a.email === "string" && typeof a.passwordHash === "string",
    );
    const currentUserId = accounts.some((a) => a.id === parsed.currentUserId) ? parsed.currentUserId : null;
    return { version: 1, accounts, currentUserId };
  } catch {
    return emptyStore();
  }
}

function writeStore(store: AuthStore): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(AUTH_KEY, JSON.stringify(store));
  const current = store.accounts.find((a) => a.id === store.currentUserId);
  setApiUserContext(current ? { id: current.id, email: current.email } : null);
}

function publicUser(account: LocalAccount): User {
  return {
    id: account.id,
    email: account.email,
    name: account.name,
    plan: account.plan === "pro" ? "pro" : "free",
    created_at: account.created_at,
  };
}

function currentAccount(): LocalAccount | null {
  const store = readStore();
  return store.accounts.find((a) => a.id === store.currentUserId) || null;
}

/** Rehydrate the API headers from localStorage on first render. */
export function hydrateAuthContext(): User | null {
  const account = currentAccount();
  setApiUserContext(account ? { id: account.id, email: account.email } : null);
  return account ? publicUser(account) : null;
}

export function getCurrentUser(): User | null {
  const account = currentAccount();
  return account ? publicUser(account) : null;
}

export async function signUp(emailInput: string, password: string, nameInput: string): Promise<User> {
  const email = normalizeEmail(emailInput);
  if (!validEmail(email)) throw new AuthError("Enter a valid email address.");
  if (password.length < 8) throw new AuthError("Use at least 8 characters for your password.");

  const store = readStore();
  if (store.accounts.some((a) => a.email === email)) {
    throw new AuthError("An account with that email already exists. Sign in instead.");
  }

  const account: LocalAccount = {
    id: newId(),
    email,
    name: (nameInput || email.split("@")[0]).trim().slice(0, 120),
    plan: "free",
    created_at: new Date().toISOString(),
    passwordHash: await derivePasswordHash(email, password),
  };
  store.accounts.push(account);
  store.currentUserId = account.id;
  writeStore(store);

  // Best effort only: a missing worker must never block cloud sign-up.
  void syncAccount(account);
  return publicUser(account);
}

export async function signIn(emailInput: string, password: string): Promise<User> {
  const email = normalizeEmail(emailInput);
  if (!validEmail(email)) throw new AuthError("Enter a valid email address.");
  if (!password) throw new AuthError("Enter your password.");

  const passwordHash = await derivePasswordHash(email, password);
  const store = readStore();
  const local = store.accounts.find((a) => a.email === email);

  if (local) {
    if (!safeEqual(local.passwordHash.toLowerCase(), passwordHash.toLowerCase())) {
      throw new AuthError("Incorrect email or password.");
    }
    store.currentUserId = local.id;
    writeStore(store);
    void syncAccount(local);
    return publicUser(local);
  }

  // First sign-in on this browser for an account that exists on the worker.
  if (await api.ping()) {
    try {
      const remote = await api.authSignIn(email, passwordHash);
      const account: LocalAccount = {
        id: remote.id,
        email: remote.email,
        name: remote.name,
        plan: remote.plan === "pro" ? "pro" : "free",
        created_at: remote.created_at,
        passwordHash,
      };
      store.accounts.push(account);
      store.currentUserId = account.id;
      writeStore(store);
      return publicUser(account);
    } catch {
      // Fall through to the same friendly error as offline mode.
    }
  }

  throw new AuthError("Incorrect email or password.");
}

export function signOut(): void {
  const store = readStore();
  store.currentUserId = null;
  writeStore(store);
}

export function setDemoPlan(plan: "free" | "pro"): User | null {
  const store = readStore();
  const account = store.accounts.find((a) => a.id === store.currentUserId);
  if (!account) return null;
  account.plan = plan;
  writeStore(store);
  void syncAccount(account);
  return publicUser(account);
}

export async function syncCurrentAccount(): Promise<boolean> {
  const account = currentAccount();
  return account ? syncAccount(account) : false;
}

async function syncAccount(account: LocalAccount): Promise<boolean> {
  if (!(await api.ping())) return false;
  try {
    const remote = await api.authSync({
      id: account.id,
      email: account.email,
      name: account.name,
      plan: account.plan,
      passwordHash: account.passwordHash,
    });
    const store = readStore();
    const local = store.accounts.find((a) => a.id === account.id);
    if (local) {
      local.plan = remote.plan === "pro" ? "pro" : "free";
      local.name = remote.name || local.name;
      writeStore(store);
    }
    return true;
  } catch {
    return false;
  }
}
