"use client";

import { useEffect, useState } from "react";
import { api, ApiError, Cart, Order, rupees } from "@/lib/api";
import OrderTracker from "./OrderTracker";

export function CartPanel({ token, cart, onCart }: { token: string; cart: Cart | null; onCart: (c: Cart) => void }) {
  const [error, setError] = useState("");

  async function run(p: Promise<Cart>) {
    setError("");
    try {
      onCart(await p);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong");
    }
  }
  const setQty = (id: string, quantity: number) =>
    run(api<Cart>(`/api/cart/items/${id}`, token, { method: "PATCH", body: JSON.stringify({ quantity }) }));
  const clear = () => run(api<Cart>("/api/cart", token, { method: "DELETE" }));

  if (!cart || cart.items.length === 0)
    return (
      <div className="empty">
        <p>Your cart is empty.</p>
        <p className="hint">Ask Genie for something and it will show up here live.</p>
      </div>
    );

  return (
    <div className="cart" data-testid="cart">
      <div className="cart-head">
        <strong>{cart.restaurant_name}</strong>
        <button className="link" onClick={clear}>
          Clear
        </button>
      </div>
      <ul className="lines">
        {cart.items.map((i) => (
          <li key={i.dish_id}>
            <div className="line-main">
              <span className={`veg ${i.veg_type}`} title={i.veg_type} aria-label={i.veg_type} />
              <span className="line-name">{i.name}</span>
            </div>
            <div className="qty">
              <button aria-label={`Fewer ${i.name}`} onClick={() => setQty(i.dish_id, i.quantity - 1)}>
                &minus;
              </button>
              <span>{i.quantity}</span>
              <button aria-label={`More ${i.name}`} onClick={() => setQty(i.dish_id, i.quantity + 1)}>
                +
              </button>
              <span className="price">{rupees(i.line_total)}</span>
            </div>
          </li>
        ))}
      </ul>
      <div className="total">
        <span>Total</span>
        <strong>{rupees(cart.subtotal)}</strong>
      </div>
      <div className="meta">
        {cart.eta_minutes != null && <span>About {cart.eta_minutes} min</span>}
        {cart.over_budget && <span className="warn">Above your {rupees(cart.budget)} budget</span>}
        {cart.warnings.map((w) => (
          <span key={w} className="warn">
            {w}
          </span>
        ))}
      </div>
      <p className="hint">To order, ask Genie to place it. It will show a preview and wait for your yes.</p>
      {error && <p className="error small">{error}</p>}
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

  if (orders === null) return <div className="empty">Loading...</div>;
  if (!orders.length)
    return (
      <div className="empty">
        <p>No orders yet.</p>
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

  if (lines === null) return <div className="empty">Loading...</div>;
  if (!lines.length)
    return (
      <div className="empty">
        <p>Genie has nothing to remember yet.</p>
        <p className="hint">After your first order it learns your favourite dishes and cuisines, and uses them to suggest things.</p>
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