"use client";

import { useEffect, useState } from "react";
import { api, ApiError, ProfileInput } from "@/lib/api";
import { useTheme } from "@/lib/theme";
import { Moon, Sun } from "./Icons";
import ProfileForm from "./ProfileForm";

type Mode = "demo" | "signup" | "login";

export default function Welcome({ onAuthed }: { onAuthed: (token: string) => void }) {
  const [mode, setMode] = useState<Mode>("demo");
  const [profile, setProfile] = useState<ProfileInput>({
    diet: "veg",
    allergens: [],
    city: "Bengaluru",
    address: "",
    budget: 500,
  });
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [slow, setSlow] = useState(false);
  const { theme, toggle } = useTheme();

  useEffect(() => {
    if (!busy) return setSlow(false);
    const t = setTimeout(() => setSlow(true), 5000);
    return () => clearTimeout(t);
  }, [busy]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      let res: { token: string };
      if (mode === "demo") res = await api("/api/eval/token", null, { method: "POST", body: JSON.stringify(profile) });
      else if (mode === "signup")
        res = await api("/api/auth/signup", null, { method: "POST", body: JSON.stringify({ ...profile, email, password, name }) });
      else res = await api("/api/auth/login", null, { method: "POST", body: JSON.stringify({ email, password }) });
      onAuthed(res.token);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Could not reach the server. If it was asleep, wait a few seconds and try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="welcome">
      <button className="icon-btn welcome-top" onClick={toggle} aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}>
        {theme === "dark" ? <Sun /> : <Moon />}
      </button>
      <section className="hero">
        <div className="logo">
          Twiggy <span>Genie</span>
        </div>
        <h1>Order food by <em>just asking.</em></h1>
        <p>
          Tell Genie what you feel like. It searches real menus, respects your diet and allergies, shows you the cart,
          and orders only after you say yes.
        </p>
        <ul className="points">
          <li>Allergen and diet rules are enforced by the server, not just the AI</li>
          <li>Every tool call is visible, so you can see exactly what Genie did</li>
          <li>Built on an MCP server: the same tools work from Claude Desktop or Cursor</li>
        </ul>
      </section>

      <form className="card auth" onSubmit={submit}>
        <div className="tabs" role="tablist">
          <button type="button" role="tab" aria-selected={mode === "demo"} className={mode === "demo" ? "on" : ""} onClick={() => setMode("demo")}>
            Quick start
          </button>
          <button type="button" role="tab" aria-selected={mode === "signup"} className={mode === "signup" ? "on" : ""} onClick={() => setMode("signup")}>
            Create account
          </button>
          <button type="button" role="tab" aria-selected={mode === "login"} className={mode === "login" ? "on" : ""} onClick={() => setMode("login")}>
            Sign in
          </button>
        </div>

        {mode === "demo" && <p className="hint">No sign-up needed. Set your profile and start chatting with a fresh demo account.</p>}

        {mode !== "demo" && (
          <div className="form">
            {mode === "signup" && (
              <label>
                Name
                <input value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />
              </label>
            )}
            <label>
              Email
              <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
            </label>
            <label>
              Password
              <input
                type="password"
                required
                minLength={mode === "signup" ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete={mode === "signup" ? "new-password" : "current-password"}
              />
            </label>
          </div>
        )}

        {mode !== "login" && <ProfileForm value={profile} onChange={setProfile} />}

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="primary" disabled={busy}>
          {busy ? "One moment..." : mode === "demo" ? "Start ordering" : mode === "signup" ? "Create account" : "Sign in"}
        </button>
        {slow && <p className="wake">Waking up the kitchen... the free server sleeps when idle and can take up to a minute.</p>}
      </form>
    </main>
  );
}