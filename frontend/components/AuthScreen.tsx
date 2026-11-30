"use client";

import { useState } from "react";
import { AuthError, signIn, signUp } from "@/lib/auth";
import { User } from "@/lib/types";

type Props = {
  onAuthenticated: (user: User) => void;
};

type Mode = "signin" | "signup";

export default function AuthScreen({ onAuthenticated }: Props) {
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const switchMode = (next: Mode) => {
    setMode(next);
    setMessage(null);
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setMessage(null);
    setBusy(true);
    try {
      const user = mode === "signin"
        ? await signIn(email, password)
        : await signUp(email, password, name);
      onAuthenticated(user);
    } catch (error) {
      if (error instanceof AuthError) setMessage(error.message);
      else setMessage("Could not continue. Please try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="auth-page">
      <section className="auth-card">
        <div className="auth-brand">
          <div className="logo">CF</div>
          <div>
            <div className="brand-name">ClipForge AI</div>
            <div className="muted small">Cloud workspace</div>
          </div>
        </div>

        <div className="auth-heading">
          <h1>{mode === "signin" ? "Welcome back" : "Create your account"}</h1>
          <p className="muted">
            {mode === "signin"
              ? "Sign in to open your ClipForge dashboard."
              : "Start free. Your account works even when the local video worker is offline."}
          </p>
        </div>

        <div className="auth-tabs" role="tablist" aria-label="Authentication mode">
          <button
            type="button"
            className={`auth-tab ${mode === "signin" ? "active" : ""}`}
            role="tab"
            aria-selected={mode === "signin"}
            onClick={() => switchMode("signin")}
          >
            Sign In
          </button>
          <button
            type="button"
            className={`auth-tab ${mode === "signup" ? "active" : ""}`}
            role="tab"
            aria-selected={mode === "signup"}
            onClick={() => switchMode("signup")}
          >
            Create Account
          </button>
        </div>

        <form className="auth-form" onSubmit={submit}>
          {mode === "signup" && (
            <label className="field">
              <span>Display name</span>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Your name"
                autoComplete="name"
              />
            </label>
          )}
          <label className="field">
            <span>Email</span>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              autoComplete="email"
              required
            />
          </label>
          <label className="field">
            <span>Password</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === "signup" ? "At least 8 characters" : "Your password"}
              autoComplete={mode === "signup" ? "new-password" : "current-password"}
              minLength={mode === "signup" ? 8 : undefined}
              required
            />
          </label>

          {message && <div className="auth-message">{message}</div>}

          <button className="btn primary full auth-submit" type="submit" disabled={busy}>
            {busy ? "Please wait…" : mode === "signin" ? "Sign In" : "Create Account"}
          </button>
        </form>

        <p className="muted small auth-footnote">
          Accounts stay in this browser and sync silently with your video worker when it is online.
        </p>
      </section>
    </main>
  );
}
