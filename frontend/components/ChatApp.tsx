"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError, Cart, Profile, ProfileInput, allergenLabel, DIETS, rupees } from "@/lib/api";
import Chat from "./Chat";
import { CartPanel, MemoryPanel, OrdersPanel } from "./Panels";
import ProfileForm from "./ProfileForm";

type Tab = "cart" | "orders" | "memory";

export default function ChatApp({ token, onSignOut }: { token: string; onSignOut: () => void }) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [tab, setTab] = useState<Tab>("cart");
  const [panelOpen, setPanelOpen] = useState(false);
  const [resetKey, setResetKey] = useState(0);
  const [ordersKey, setOrdersKey] = useState(0);
  const [memoryKey, setMemoryKey] = useState(0);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<ProfileInput | null>(null);
  const [formError, setFormError] = useState("");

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

  const onOrderPlaced = useCallback(() => setOrdersKey((k) => k + 1), []);
  const onMemory = useCallback(() => setMemoryKey((k) => k + 1), []);
  const onCart = useCallback((c: Cart) => setCart(c), []);

  async function saveProfile() {
    if (!draft) return;
    setFormError("");
    try {
      setProfile(await api<Profile>("/api/me", token, { method: "PATCH", body: JSON.stringify(draft) }));
      setEditing(false);
    } catch (e) {
      setFormError(e instanceof Error ? e.message : "Could not save");
    }
  }

  function newChat() {
    setResetKey((k) => k + 1);
    api<Cart>("/api/cart", token)
      .then(setCart)
      .catch(() => {});
  }

  const count = cart?.item_count ?? 0;

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <span className="logo-sm" aria-hidden>
            T
          </span>
          <strong>Twiggy Genie</strong>
        </div>
        {profile && (
          <div className="profile-chips" aria-label="Your profile">
            <span className="chip static">{DIETS.find((d) => d.value === profile.diet)?.label ?? profile.diet}</span>
            {profile.allergens.map((a) => (
              <span key={a} className="chip static warn">
                no {allergenLabel(a)}
              </span>
            ))}
            <span className="chip static">{profile.city}</span>
            <span className="chip static">budget {rupees(profile.budget)}</span>
          </div>
        )}
        <div className="top-actions">
          <button
            className="ghost small"
            onClick={() => {
              if (profile) {
                setDraft({
                  diet: profile.diet,
                  allergens: profile.allergens,
                  city: profile.city,
                  address: profile.address,
                  budget: profile.budget,
                });
                setEditing(true);
              }
            }}
          >
            Profile
          </button>
          <button className="ghost small" onClick={newChat}>
            New chat
          </button>
          <button className="ghost small" onClick={onSignOut}>
            Sign out
          </button>
          <button className="ghost small panel-toggle" onClick={() => setPanelOpen((o) => !o)}>
            Cart{count ? ` (${count})` : ""}
          </button>
        </div>
      </header>

      <main className="layout">
        <Chat
          token={token}
          onCart={onCart}
          onOrderPlaced={onOrderPlaced}
          onMemoryMayChange={onMemory}
          resetKey={resetKey}
        />
        <aside className={`side ${panelOpen ? "open" : ""}`} aria-label="Cart, orders and memory">
          <div className="tabs" role="tablist">
            {(["cart", "orders", "memory"] as Tab[]).map((t) => (
              <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>
                {t === "cart" ? `Cart${count ? ` (${count})` : ""}` : t === "orders" ? "Orders" : "Memory"}
              </button>
            ))}
          </div>
          <div className="side-body">
            {tab === "cart" && <CartPanel token={token} cart={cart} onCart={onCart} />}
            {tab === "orders" && <OrdersPanel token={token} refreshKey={ordersKey} />}
            {tab === "memory" && <MemoryPanel token={token} refreshKey={memoryKey} />}
          </div>
        </aside>
      </main>

      {editing && draft && (
        <div className="modal" role="dialog" aria-modal="true" aria-label="Edit profile">
          <div className="card modal-card">
            <h3>Your profile</h3>
            <p className="hint">Genie always respects these. Allergies and diet are enforced in code, not just in the prompt.</p>
            <ProfileForm value={draft} onChange={setDraft} />
            {formError && <p className="error">{formError}</p>}
            <div className="actions">
              <button className="primary" onClick={saveProfile}>
                Save
              </button>
              <button className="ghost" onClick={() => setEditing(false)}>
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}