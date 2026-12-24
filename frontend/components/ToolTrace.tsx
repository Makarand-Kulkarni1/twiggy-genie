"use client";

import { useState } from "react";
import { rupees } from "@/lib/api";

export type Step = {
  id: string;
  name: string;
  args: Record<string, unknown>;
  status: "running" | "ok" | "error";
  guardrail?: string | null;
  result?: unknown;
};

const LABELS: Record<string, string> = {
  search_restaurants: "Searched restaurants",
  get_menu: "Opened a menu",
  add_to_cart: "Added to cart",
  update_cart_item: "Changed the cart",
  clear_cart: "Cleared the cart",
  view_cart: "Checked the cart",
  preview_order: "Previewed the order",
  place_order: "Placed the order",
  track_order: "Checked order status",
  cancel_order: "Cancelled the order",
  get_profile: "Read your profile",
};

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Obj = Record<string, any>;

function summarize(step: Step): string {
  const r = step.result as Obj | string | undefined;
  if (step.status === "running") return "working...";
  if (typeof r === "string") return r.replace(/^Error executing tool \w+:\s*/, "").slice(0, 140);
  if (!r) return "";
  switch (step.name) {
    case "search_restaurants":
      return `${r.total_matches} restaurants found` + (r.hidden_unsafe_dishes ? `, ${r.hidden_unsafe_dishes} unsafe dishes hidden` : "");
    case "get_menu":
      return `${r.restaurant?.name} (${r.dishes?.length} dishes)`;
    case "add_to_cart":
    case "update_cart_item":
    case "clear_cart":
    case "view_cart":
      return `${r.item_count} item(s), ${rupees(r.subtotal ?? 0)}`;
    case "preview_order":
      return `${rupees(r.total)}, about ${r.eta_minutes} min`;
    case "place_order":
    case "track_order":
    case "cancel_order":
      return `${r.id}: ${r.status}`;
    default:
      return "";
  }
}

function argSummary(args: Record<string, unknown>): string {
  const text = Object.entries(args)
    .filter(([, v]) => v !== null && v !== undefined && v !== false)
    .map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`)
    .join(", ");
  return text.length > 90 ? text.slice(0, 90) + "..." : text;
}

const pretty = (v: unknown) => {
  const s = typeof v === "string" ? v : JSON.stringify(v, null, 2);
  return s.length > 3500 ? s.slice(0, 3500) + "\n... (truncated)" : s;
};

export default function ToolTrace({ steps }: { steps: Step[] }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  if (!steps.length) return null;
  return (
    <div className="trace" aria-label="Tool calls">
      {steps.map((s) => {
        const isOpen = !!open[s.id];
        return (
          <div key={s.id} className={`step ${s.status}`}>
            <button
              type="button"
              className="step-head"
              aria-expanded={isOpen}
              onClick={() => setOpen({ ...open, [s.id]: !isOpen })}
            >
              <span className="dot" aria-hidden />
              <span className="step-name">{LABELS[s.name] ?? s.name}</span>
              <code className="tool">{s.name}</code>
              {s.guardrail && s.status === "error" && <span className="shield">Rule: {s.guardrail}</span>}
              <span className="step-sum">{summarize(s) || argSummary(s.args)}</span>
              <span className="caret" aria-hidden>
                {isOpen ? "\u2212" : "+"}
              </span>
            </button>
            {isOpen && (
              <div className="step-body">
                <div className="label">Arguments</div>
                <pre>{pretty(s.args)}</pre>
                <div className="label">{s.status === "error" ? "Error" : "Result"}</div>
                <pre>{s.result === undefined ? "(waiting)" : pretty(s.result)}</pre>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}