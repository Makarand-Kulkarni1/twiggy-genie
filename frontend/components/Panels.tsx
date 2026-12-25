"use client";

import { useEffect, useState } from "react";
import { api, ApiError, Cart, Order, rupees } from "@/lib/api";
import { dishArt } from "@/lib/dishart";
import { useToast } from "@/lib/toast";
import { Bag, Minus, Plus } from "./Icons";
import OrderTracker from "./OrderTracker";

export function CartPanel({
  token,
  cart,
  onCart,
  onAsk,
}: {
  token: string;
  cart: Cart | null;
  onCart: (c: Cart) => void;
  onAsk: (text: string) => void;
}) {
  const toast = useToast();

  async function run(p: Promise<Cart>) {
    try {
      onCart(await p);
    } catch (e) {
      toast(e instanceof ApiError ? e.message : "Something went wrong", "error");
    }
  }
  const setQty = (id: string, quantity: number) =>
    run(api<Cart>(`/api/cart/items/${id}`, token, { method: "PATCH", body: JSON.stringify({ quantity }) }));
  const clear = () => run(api<Cart>("/api/cart", token, { method: "DELETE" }));

  if (!cart || cart.items.length === 0)
    return (
      <div className="empty">
        <div className="empty-art" aria-hidden><Bag size={30} /></div>
        <p><strong>Your cart is empty</strong></p>
        <p className="hint">Ask Genie for something, or tap Add on a dish. It shows up here live.</p>
      </div>
    );

  const pct = Math.min(100, Math.round((cart.subtotal / Math.max(cart.budget, 1)) * 100));
  return (
    <div className="cart" data-testid="cart">
      <div className="cart-head">
        <div>
          <span className="eyebrow">From</span>
          <strong>{cart.restaurant_name}</strong>
        </div>
        <button className="link" onClick={clear}>
          Clear
        </button>
      </div>

      <ul className="cart-lines">
        {cart.items.map((i) => (
          <li key={`${i.dish_id}-${i.quantity}`} className="cart-line">
            <span className="emo" aria-hidden>{dishArt(i.name).emoji}</span>
            <div className="grow">
              <span className="line-name">
                <span className={`veg-dot ${i.veg_type}`} aria-label={i.veg_type} /> {i.name}
              </span>
              <span className="sub">{rupees(i.unit_price)} each</span>
            </div>
            <div className="qty">
              <button aria-label={`Fewer ${i.name}`} onClick={() => setQty(i.dish_id, i.quantity - 1)}>
                <Minus size={14} />
              </button>
              <span>{i.quantity}</span>
              <button aria-label={`More ${i.name}`} onClick={() => setQty(i.dish_id, i.quantity + 1)}>
                <Plus size={14} />
              </button>
            </div>
            <b className="price">{rupees(i.line_total)}</b>
          </li>
        ))}
      </ul>

      <div className="budget" aria-label="Budget used">
        <div className="budget-bar">
          <div className={`budget-fill ${cart.over_budget ? "over" : ""}`} style={{ width: `${pct}%` }} />
        </div>
        <span className="sub">{rupees(cart.subtotal)} of your {rupees(cart.budget)} budget</span>
      </div>

      <div className="total">
        <span>Total</span>
        <strong>{rupees(cart.subtotal)}</strong>
      </div>
      <div className="meta">
        {cart.eta_minutes != null && <span>About {cart.eta_minutes} min</span>}
        {cart.warnings.map((w) => (
          <span key={w} className="warn">{w}</span>
        ))}
      </div>

      <button className="primary wide" onClick={() => onAsk("Show me the preview of my cart")}>
        Review and order
      </button>
      <p className="hint">Genie shows a preview first and orders only after you say yes.</p>
    </div>
  );
}

export function OrdersPanel({ token, refreshKey }: { token: string; refreshKey: number }) {
  const [orders, setOrders] = useState<Order[] | null>(null);
  useEffect(() => {
    api<Order[]>("/api/orders", token)
      .then(setOrders)
      .catch(() => setOrders([]));
  }, [token, refreshKey]);

  if (orders === null)
    return (
      <div className="orders">
        <div className="tracker skeleton" />
        <div className="tracker skeleton" />
      </div>
    );
  if (!orders.length)
    return (
      <div className="empty">
        <div className="empty-art" aria-hidden>{"\u{1F6F5}"}</div>
        <p><strong>No orders yet</strong></p>
        <p className="hint">Placed orders show up here and update live.</p>
      </div>
    );
  return (
    <div className="orders">
      {orders.map((o) => (
        <OrderTracker key={o.id} orderId={o.id} token={token} initial={o} />
      ))}
    </div>
  );
}

export function MemoryPanel({ token, refreshKey }: { token: string; refreshKey: number }) {
  const [lines, setLines] = useState<string[] | null>(null);
  useEffect(() => {
    api<{ lines: string[] }>("/api/memory", token)
      .then((r) => setLines(r.lines))
      .catch(() => setLines([]));
  }, [token, refreshKey]);

  if (lines === null) return <div className="tracker skeleton" />;
  if (!lines.length)
    return (
      <div className="empty">
        <div className="empty-art" aria-hidden>{"\u{1F9E0}"}</div>
        <p><strong>Nothing remembered yet</strong></p>
        <p className="hint">After your first order Genie learns your favourite dishes and cuisines and uses them to suggest things.</p>
      </div>
    );
  return (
    <div className="memory">
      <p className="hint">What Genie has learned from your past orders:</p>
      <ul>
        {lines.map((l) => (
          <li key={l}>{l}</li>
        ))}
      </ul>
    </div>
  );
}