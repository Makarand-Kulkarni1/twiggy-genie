"use client";

import { useEffect, useState } from "react";
import { api, Order, rupees, streamOrder } from "@/lib/api";

const STAGES = [
  { key: "PLACED", label: "Placed" },
  { key: "ACCEPTED", label: "Accepted" },
  { key: "PREPARING", label: "Preparing" },
  { key: "OUT_FOR_DELIVERY", label: "On the way" },
  { key: "DELIVERED", label: "Delivered" },
];
const FINAL = new Set(["DELIVERED", "CANCELLED"]);

/** Live order status (G3): subscribes to the order's SSE stream and updates as it moves. */
export default function OrderTracker({
  orderId,
  token,
  initial,
  onChange,
}: {
  orderId: string;
  token: string;
  initial?: Order;
  onChange?: (o: Order) => void;
}) {
  const [order, setOrder] = useState<Order | null>(initial ?? null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (initial && FINAL.has(initial.status)) return;
    const ac = new AbortController();
    (async () => {
      try {
        for await (const ev of streamOrder(token, orderId, ac.signal)) {
          if (ev.type === "order") {
            setOrder(ev.order);
            onChange?.(ev.order);
          } else setError(ev.message);
        }
      } catch {
        if (!ac.signal.aborted) setError("Live updates paused. Refresh to reconnect.");
      }
    })();
    return () => ac.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orderId, token]);

  async function cancel() {
    try {
      const o = await api<Order>(`/api/orders/${orderId}/cancel`, token, { method: "POST" });
      setOrder(o);
      onChange?.(o);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not cancel");
    }
  }

  if (!order) return <div className="tracker card">Loading order {orderId}...</div>;
  const cancelled = order.status === "CANCELLED";
  const at = STAGES.findIndex((s) => s.key === order.status);

  return (
    <div className={`tracker card ${cancelled ? "cancelled" : ""}`} data-status={order.status}>
      <div className="tracker-head">
        <strong>{order.id}</strong>
        <span>{order.restaurant_name}</span>
        <span className="status-pill">{cancelled ? "Cancelled" : STAGES[at]?.label}</span>
      </div>
      {!cancelled && (
        <ol className="stages">
          {STAGES.map((s, i) => (
            <li key={s.key} className={i < at ? "done" : i === at ? "now" : ""}>
              <span className="bar" />
              <span>{s.label}</span>
            </li>
          ))}
        </ol>
      )}
      <div className="meta">
        <span>{order.items.map((i) => `${i.quantity}\u00d7 ${i.name}`).join(", ")}</span>
        <span>{rupees(order.total)}</span>
        {!FINAL.has(order.status) && <span>{order.minutes_remaining} min left</span>}
      </div>
      {order.can_cancel && (
        <button className="ghost small" onClick={cancel}>
          Cancel order
        </button>
      )}
      {error && <p className="error small">{error}</p>}
    </div>
  );
}