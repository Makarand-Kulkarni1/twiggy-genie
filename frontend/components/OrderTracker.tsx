"use client";

import { useEffect, useRef, useState } from "react";
import { api, Order, rupees, streamOrder } from "@/lib/api";
import { useToast } from "@/lib/toast";

const STAGES = [
  { key: "PLACED", label: "Placed", say: "is placed" },
  { key: "ACCEPTED", label: "Accepted", say: "was accepted by the restaurant" },
  { key: "PREPARING", label: "Preparing", say: "is being prepared" },
  { key: "OUT_FOR_DELIVERY", label: "On the way", say: "is on the way \u{1F6F5}" },
  { key: "DELIVERED", label: "Delivered", say: "was delivered. Enjoy! \u{1F389}" },
];
const FINAL = new Set(["DELIVERED", "CANCELLED"]);

/** Live order status (G3): subscribes to the order's SSE stream, animates the scooter, announces each change. */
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
  const toast = useToast();
  const [order, setOrder] = useState<Order | null>(initial ?? null);
  const [error, setError] = useState("");
  const last = useRef<string | null>(initial?.status ?? null);

  useEffect(() => {
    if (initial && FINAL.has(initial.status)) return;
    const ac = new AbortController();
    (async () => {
      try {
        for await (const ev of streamOrder(token, orderId, ac.signal)) {
          if (ev.type === "order") {
            const o = ev.order;
            if (last.current && o.status !== last.current) {
              const stage = STAGES.find((s) => s.key === o.status);
              if (stage) toast(`Order ${o.id} ${stage.say}`, o.status === "DELIVERED" ? "success" : "info", `order-${o.id}-${o.status}`);
              else if (o.status === "CANCELLED") toast(`Order ${o.id} was cancelled`, "error", `order-${o.id}-${o.status}`);
            }
            last.current = o.status;
            setOrder(o);
            onChange?.(o);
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
      last.current = o.status;
      setOrder(o);
      onChange?.(o);
      toast(`Order ${o.id} was cancelled`, "error", `order-${o.id}-CANCELLED`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not cancel");
    }
  }

  if (!order) return <div className="tracker skeleton" aria-busy="true" />;
  const cancelled = order.status === "CANCELLED";
  const at = Math.max(0, STAGES.findIndex((s) => s.key === order.status));
  const pct = (at / (STAGES.length - 1)) * 100;
  const done = order.status === "DELIVERED";

  return (
    <section className={`tracker ${cancelled ? "cancelled" : ""} ${done ? "delivered" : ""}`} data-status={order.status} aria-label={`Order ${order.id}`}>
      <header className="tracker-head">
        <div>
          <strong>{order.id}</strong>
          <span className="sub">{order.restaurant_name}</span>
        </div>
        <span className="status-pill">{cancelled ? "Cancelled" : STAGES[at].label}</span>
      </header>

      {!cancelled && (
        <>
          <div className="road" aria-hidden>
            <div className="road-fill" style={{ width: `${pct}%` }} />
            <span className={`scooter ${done ? "arrived" : ""}`} style={{ left: `${pct}%` }}>
              {done ? "\u{1F3E0}" : "\u{1F6F5}"}
            </span>
          </div>
          <ol className="stages">
            {STAGES.map((s, i) => (
              <li key={s.key} className={i < at ? "done" : i === at ? "now" : ""}>
                {s.label}
              </li>
            ))}
          </ol>
        </>
      )}

      <div className="tracker-meta">
        <span>{order.items.map((i) => `${i.quantity}\u00d7 ${i.name}`).join(", ")}</span>
        <span className="grow" />
        <b>{rupees(order.total)}</b>
        {!FINAL.has(order.status) && <span className="countdown">{order.minutes_remaining} min left</span>}
      </div>

      {order.can_cancel && (
        <button className="ghost small" onClick={cancel}>
          Cancel order
        </button>
      )}
      {error && <p className="error small">{error}</p>}
    </section>
  );
}