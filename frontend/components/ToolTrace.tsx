"use client";

import { useState } from "react";
import { rupees } from "@/lib/api";
import { Shield } from "./Icons";

export type Step = {
  id: string;
  name: string;
  args: Record<string, unknown>;
  status: "running" | "ok" | "error";
  guardrail?: string | null;
  result?: unknown;
};

export const TOOL_META: Record<string, { label: string; doing: string; icon: string }> = {
  search_restaurants: { label: "Searched restaurants", doing: "Searching menus", icon: "\u{1F50E}" },
  get_menu: { label: "Opened a menu", doing: "Reading the menu", icon: "\u{1F4D6}" },
  add_to_cart: { label: "Added to cart", doing: "Adding to your cart", icon: "\u{1F6D2}" },
  update_cart_item: { label: "Changed the cart", doing: "Updating your cart", icon: "\u270F\uFE0F" },
  clear_cart: { label: "Cleared the cart", doing: "Clearing your cart", icon: "\u{1F9F9}" },
  view_cart: { label: "Checked the cart", doing: "Checking your cart", icon: "\u{1F9FA}" },
  preview_order: { label: "Previewed the order", doing: "Preparing your preview", icon: "\u{1F9FE}" },
  place_order: { label: "Placed the order", doing: "Placing your order", icon: "\u2705" },
  track_order: { label: "Checked order status", doing: "Checking your order", icon: "\u{1F4CD}" },
  cancel_order: { label: "Cancelled the order", doing: "Cancelling your order", icon: "\u2716\uFE0F" },
  get_profile: { label: "Read your profile", doing: "Reading your profile", icon: "\u{1F464}" },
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
      return `${r.total_matches} restaurants` + (r.hidden_unsafe_dishes ? `, ${r.hidden_unsafe_dishes} unsafe dishes hidden` : "");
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
  return text.length > 80 ? text.slice(0, 80) + "..." : text;
}

const pretty = (v: unknown) => {
  const s = typeof v === "string" ? v : JSON.stringify(v, null, 2);
  return s.length > 3500 ? s.slice(0, 3500) + "\n... (truncated)" : s;
};

export default function ToolTrace({ steps }: { steps: Step[] }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  if (!steps.length) return null;
  return (
    <ol className="trace" aria-label="What Genie did">
      {steps.map((s) => {
        const isOpen = !!open[s.id];
        const meta = TOOL_META[s.name] ?? { label: s.name, doing: s.name, icon: "\u2699\uFE0F" };
        const blocked = s.status === "error" && !!s.guardrail;
        return (
          <li key={s.id} className={`step ${s.status} ${blocked ? "blocked" : ""}`}>
            <button type="button" className="step-head" aria-expanded={isOpen} onClick={() => setOpen({ ...open, [s.id]: !isOpen })}>
              <span className="step-icon" aria-hidden>
                {blocked ? <Shield size={15} /> : meta.icon}
              </span>
              <span className="step-name">{s.status === "running" ? meta.doing + "..." : meta.label}</span>
              {blocked && <span className="shield">Safety rule: {s.guardrail}</span>}
              <span className="step-sum">{summarize(s) || argSummary(s.args)}</span>
              <span className="caret" aria-hidden>
                {isOpen ? "\u2212" : "+"}
              </span>
            </button>
            {isOpen && (
              <div className="step-body">
                <code className="tool">{s.name}</code>
                <div className="label">Arguments</div>
                <pre>{pretty(s.args)}</pre>
                <div className="label">{s.status === "error" ? "Error" : "Result"}</div>
                <pre>{s.result === undefined ? "(waiting)" : pretty(s.result)}</pre>
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}