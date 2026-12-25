"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError, Cart, Profile, ProfileInput, allergenLabel, DIETS, rupees } from "@/lib/api";
import { dayPart, fetchWeather, situationText, suggestions, Weather } from "@/lib/situation";
import { useTheme } from "@/lib/theme";
import { useToast } from "@/lib/toast";
import Chat from "./Chat";
import { Bag, Brain, Chat as ChatIcon, Moon, Receipt, Sun } from "./Icons";
import { CartPanel, MemoryPanel, OrdersPanel } from "./Panels";
import ProfileForm from "./ProfileForm";

type Tab = "cart" | "orders" | "memory";

export default function ChatApp({ token, onSignOut }: { token: string; onSignOut: () => void }) {
  const { theme, toggle } = useTheme();
  const toast = useToast();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [weather, setWeather] = useState<Weather | null>(null);
  const [tab, setTab] = useState<Tab>("cart");
  const [showPanel, setShowPanel] = useState(false); // mobile only: panel instead of chat
  const [resetKey, setResetKey] = useState(0);
  const [ordersKey, setOrdersKey] = useState(0);
  const [memoryKey, setMemoryKey] = useState(0);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<ProfileInput | null>(null);
  const [formError, setFormError] = useState("");
  const [injected, setInjected] = useState<{ id: number; text: string } | null>(null);

  useEffect(() => {
    api<Profile>("/api/me", token)
      .then(setProfile)
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) onSignOut();
      });
    api<Cart>("/api/cart", token)
      .then(setCart)
      .catch(() => {});
  }, [token, onSignOut]);

  const city = profile?.city ?? "";
  useEffect(() => {
    if (!city) return;
    const ac = new AbortController();
    fetchWeather(city, ac.signal).then(setWeather);
    return () => ac.abort();
  }, [city]);

  const part = dayPart();
  const context = useMemo(() => (city ? situationText(city, weather) : ""), [city, weather]);
  const items = useMemo(() => suggestions(profile?.diet ?? "veg", part, weather), [profile?.diet, part, weather]);

  const onOrderPlaced = useCallback(() => setOrdersKey((k) => k + 1), []);
  const onMemory = useCallback(() => setMemoryKey((k) => k + 1), []);
  const onCart = useCallback((c: Cart) => setCart(c), []);

  const ask = useCallback((text: string) => {
    setShowPanel(false);
    setInjected({ id: Date.now(), text });
  }, []);

  function openProfile() {
    if (!profile) return;
    setDraft({ diet: profile.diet, allergens: profile.allergens, city: profile.city, address: profile.address, budget: profile.budget });
    setFormError("");
    setEditing(true);
  }

  async function saveProfile() {
    if (!draft) return;
    setFormError("");
    try {
      setProfile(await api<Profile>("/api/me", token, { method: "PATCH", body: JSON.stringify(draft) }));
      setEditing(false);
      toast("Profile saved. Genie will use it from now on.", "success");
    } catch (e) {
      setFormError(e instanceof Error ? e.message : "Could not save");
    }
  }

  function newChat() {
    setResetKey((k) => k + 1);
    setShowPanel(false);
    api<Cart>("/api/cart", token)
      .then(setCart)
      .catch(() => {});
  }

  const count = cart?.item_count ?? 0;
  const goPanel = (t: Tab) => {
    setTab(t);
    setShowPanel(true);
  };

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <span className="logo-sm" aria-hidden>T</span>
          <strong>Twiggy <em>Genie</em></strong>
        </div>

        <button className="profile-chips" onClick={openProfile} aria-label="Edit your profile" disabled={!profile}>
          {profile ? (
            <>
              <span className="chip static">{DIETS.find((d) => d.value === profile.diet)?.label ?? profile.diet}</span>
              {profile.allergens.map((a) => (
                <span key={a} className="chip static warn">no {allergenLabel(a)}</span>
              ))}
              <span className="chip static">{profile.city}</span>
              <span className="chip static">{rupees(profile.budget)}</span>
            </>
          ) : (
            <>
              <span className="chip static skeleton-chip" />
              <span className="chip static skeleton-chip" />
            </>
          )}
        </button>

        <div className="top-actions">
          <button className="ghost small hide-sm" onClick={newChat}>New chat</button>
          <button className="ghost small hide-sm" onClick={onSignOut}>Sign out</button>
          <button
            className="icon-btn theme-toggle"
            onClick={toggle}
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            title={theme === "dark" ? "Light mode" : "Dark mode"}
          >
            {theme === "dark" ? <Sun /> : <Moon />}
          </button>
        </div>
      </header>

      <main className={`layout ${showPanel ? "show-panel" : ""}`}>
        <Chat
          token={token}
          profile={profile}
          context={context}
          part={part}
          weather={weather}
          suggestionItems={items}
          onCart={onCart}
          onOrderPlaced={onOrderPlaced}
          onMemoryMayChange={onMemory}
          resetKey={resetKey}
          injected={injected}
        />
        <aside className="side" aria-label="Cart, orders and memory">
          <div className="tabs" role="tablist">
            {(["cart", "orders", "memory"] as Tab[]).map((t) => (
              <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>
                {t === "cart" ? `Cart${count ? ` (${count})` : ""}` : t === "orders" ? "Orders" : "Memory"}
              </button>
            ))}
          </div>
          <div className="side-body">
            {tab === "cart" && <CartPanel token={token} cart={cart} onCart={onCart} onAsk={ask} />}
            {tab === "orders" && <OrdersPanel token={token} refreshKey={ordersKey} />}
            {tab === "memory" && <MemoryPanel token={token} refreshKey={memoryKey} />}
          </div>
          <div className="side-foot show-sm">
            <button className="ghost small" onClick={newChat}>New chat</button>
            <button className="ghost small" onClick={onSignOut}>Sign out</button>
          </div>
        </aside>
      </main>

      <nav className="bottom-nav" aria-label="Main">
        <button className={!showPanel ? "on" : ""} onClick={() => setShowPanel(false)}>
          <ChatIcon size={20} />
          <span>Chat</span>
        </button>
        <button className={showPanel && tab === "cart" ? "on" : ""} onClick={() => goPanel("cart")}>
          <span className="nav-ico"><Bag size={20} />{count > 0 && <b className="badge">{count}</b>}</span>
          <span>Cart</span>
        </button>
        <button className={showPanel && tab === "orders" ? "on" : ""} onClick={() => goPanel("orders")}>
          <Receipt size={20} />
          <span>Orders</span>
        </button>
        <button className={showPanel && tab === "memory" ? "on" : ""} onClick={() => goPanel("memory")}>
          <Brain size={20} />
          <span>Memory</span>
        </button>
      </nav>

      {editing && draft && (
        <div className="modal" role="dialog" aria-modal="true" aria-label="Edit profile" onClick={(e) => e.target === e.currentTarget && setEditing(false)}>
          <div className="card modal-card">
            <h3>Your profile</h3>
            <p className="hint">Genie always respects these. Allergies and diet are enforced in code, not just in the prompt.</p>
            <ProfileForm value={draft} onChange={setDraft} />
            {formError && <p className="error">{formError}</p>}
            <div className="actions">
              <button className="primary" onClick={saveProfile}>Save</button>
              <button className="ghost" onClick={() => setEditing(false)}>Cancel</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}