"use client";

import { useState } from "react";
import { api, ApiError, Cart, Dish, rupees } from "@/lib/api";
import { dishArt } from "@/lib/dishart";
import { useToast } from "@/lib/toast";
import { Plus, Check } from "./Icons";

export type Pick = { dish: Dish; restaurant: string };

/** Horizontal strip of the dishes Genie found. "Add" goes through the same server-side rules as the chat. */
export default function DishCards({ picks, token, onCart }: { picks: Pick[]; token: string; onCart: (c: Cart) => void }) {
  const toast = useToast();
  const [added, setAdded] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState<string | null>(null);

  async function add(d: Dish) {
    setBusy(d.id);
    try {
      const cart = await api<Cart>("/api/cart/items", token, { method: "POST", body: JSON.stringify({ dish_id: d.id, quantity: 1 }) });
      onCart(cart);
      setAdded((a) => ({ ...a, [d.id]: true }));
      toast(`${d.name} added to your cart`, "success");
    } catch (e) {
      toast(e instanceof ApiError ? e.message : "Could not add that dish", "error");
    } finally {
      setBusy(null);
    }
  }

  if (!picks.length) return null;
  return (
    <div className="picks" role="list" aria-label="Dishes Genie found">
      {picks.map(({ dish, restaurant }) => {
        const art = dishArt(dish.name);
        return (
          <article key={dish.id} className="pick" role="listitem">
            <div className="pick-art" style={{ background: art.gradient }} aria-hidden>
              <span>{art.emoji}</span>
              <span className={`veg-dot ${dish.veg_type}`} title={dish.veg_type} />
            </div>
            <div className="pick-body">
              <strong title={dish.name}>{dish.name}</strong>
              <span className="pick-sub">{restaurant}</span>
              <div className="pick-meta">
                <span>{"\u{1F336}\uFE0F".repeat(Math.min(dish.spice_level, 4)) || "mild"}</span>
                <span>{"\u2605"} {dish.rating}</span>
                <span>{dish.eta_minutes} min</span>
              </div>
              <div className="pick-foot">
                <b>{rupees(dish.price)}</b>
                {dish.allowed ? (
                  <button className="add" disabled={busy === dish.id} onClick={() => add(dish)} aria-label={`Add ${dish.name}`}>
                    {added[dish.id] ? <Check size={15} /> : <Plus size={15} />}
                    {added[dish.id] ? "Added" : "Add"}
                  </button>
                ) : (
                  <span className="blocked-pill" title={dish.blocked_reasons.join(", ")}>Not for you</span>
                )}
              </div>
            </div>
          </article>
        );
      })}
    </div>
  );
}