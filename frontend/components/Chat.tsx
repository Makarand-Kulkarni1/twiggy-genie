"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, Cart, ChatEvent, DoneMeta, Order, Preview, streamChat } from "@/lib/api";
import OrderTracker from "./OrderTracker";
import PreviewCard from "./PreviewCard";
import RichText from "./RichText";
import ToolTrace, { Step } from "./ToolTrace";

export const CONV_KEY = "twiggy.conv";

type Msg = {
  id: string;
  role: "user" | "assistant";
  text: string;
  steps: Step[];
  orderIds: string[];
  pending?: boolean;
  error?: string;
  meta?: DoneMeta;
};

const SUGGESTIONS = [
  "Order something spicy under 300 that arrives in 30 minutes",
  "A light lunch for one, nothing heavy",
  "Chicken biryani for two",
  "Something nice",
];

let counter = 0;
const uid = () => `m${Date.now().toString(36)}${counter++}`;

type HistoryRow = { role: string; text?: string; name?: string; args?: Record<string, unknown>; result?: unknown };

/** Rebuilds the chat (with its tool trace) from the stored conversation after a page reload. */
function fromHistory(rows: HistoryRow[]): Msg[] {
  const out: Msg[] = [];
  let cur: Msg | null = null;
  for (const r of rows) {
    if (r.role === "user" && r.text !== undefined) {
      out.push({ id: uid(), role: "user", text: r.text, steps: [], orderIds: [] });
      cur = null;
      continue;
    }
    if (!cur) {
      cur = { id: uid(), role: "assistant", text: "", steps: [], orderIds: [] };
      out.push(cur);
    }
    if (r.role === "assistant" && r.text) cur.text += (cur.text ? "\n\n" : "") + r.text;
    if (r.role === "tool_call") {
      cur.steps.push({ id: uid(), name: r.name ?? "tool", args: r.args ?? {}, status: "running" });
    }
    if (r.role === "tool_result") {
      const step = [...cur.steps].reverse().find((s) => s.name === r.name && s.status === "running");
      const body = (r.result ?? {}) as { result?: unknown; error?: string };
      if (step) {
        if (body.error) {
          step.status = "error";
          step.result = body.error;
          step.guardrail = /^([A-Z_]{4,}):/.exec(body.error)?.[1] ?? null;
        } else {
          step.status = "ok";
          step.result = body.result;
          const id = (body.result as { id?: string } | undefined)?.id;
          if (r.name === "place_order" && typeof id === "string" && id.startsWith("ORD-")) cur.orderIds.push(id);
        }
      }
    }
  }
  // a half-finished trailing step (a closed tab mid-call) should not spin forever
  for (const m of out) for (const s of m.steps) if (s.status === "running") s.status = "error";
  return out;
}

export default function Chat({
  token,
  onCart,
  onOrderPlaced,
  onMemoryMayChange,
  resetKey,
}: {
  token: string;
  onCart: (c: Cart) => void;
  onOrderPlaced: () => void;
  onMemoryMayChange: () => void;
  resetKey: number;
}) {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const convRef = useRef<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const boxRef = useRef<HTMLTextAreaElement>(null);

  // load (or clear) the conversation
  useEffect(() => {
    abortRef.current?.abort();
    setBusy(false);
    let id: string | null = null;
    try {
      id = resetKey === 0 ? localStorage.getItem(CONV_KEY) : null;
      if (resetKey > 0) localStorage.removeItem(CONV_KEY);
    } catch {
      /* ignore */
    }
    convRef.current = id;
    setMessages([]);
    if (!id) return;
    api<HistoryRow[]>(`/api/conversations/${id}/messages`, token)
      .then((rows) => setMessages(fromHistory(rows)))
      .catch(() => {
        convRef.current = null;
        try {
          localStorage.removeItem(CONV_KEY);
        } catch {
          /* ignore */
        }
      });
  }, [token, resetKey]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  const patchLast = useCallback((fn: (m: Msg) => Msg) => {
    setMessages((all) => {
      if (!all.length) return all;
      const copy = all.slice();
      copy[copy.length - 1] = fn(copy[copy.length - 1]);
      return copy;
    });
  }, []);

  const apply = useCallback(
    (ev: ChatEvent) => {
      switch (ev.type) {
        case "conversation":
          convRef.current = ev.id;
          try {
            localStorage.setItem(CONV_KEY, ev.id);
          } catch {
            /* ignore */
          }
          break;
        case "text":
          patchLast((m) => ({ ...m, text: m.text + ev.delta }));
          break;
        case "tool_call":
          patchLast((m) => ({
            ...m,
            steps: [...m.steps, { id: ev.id, name: ev.name, args: ev.args, status: "running" }],
          }));
          break;
        case "tool_result":
          patchLast((m) => ({
            ...m,
            steps: m.steps.map((s) =>
              s.id === ev.id
                ? { ...s, status: ev.is_error ? "error" : "ok", guardrail: ev.guardrail ?? null, result: ev.result }
                : s,
            ),
            orderIds:
              ev.name === "place_order" && !ev.is_error && typeof (ev.result as { id?: string })?.id === "string"
                ? [...m.orderIds, (ev.result as { id: string }).id]
                : m.orderIds,
          }));
          if (ev.name === "place_order" && !ev.is_error) {
            onOrderPlaced();
            onMemoryMayChange();
          }
          break;
        case "cart":
          onCart(ev.cart);
          break;
        case "done":
          patchLast((m) => ({ ...m, pending: false, meta: ev }));
          break;
        case "error":
          patchLast((m) => ({ ...m, pending: false, error: ev.message }));
          break;
      }
    },
    [onCart, onOrderPlaced, onMemoryMayChange, patchLast],
  );

  const send = useCallback(
    async (text: string) => {
      const message = text.trim();
      if (!message || busy) return;
      setInput("");
      setBusy(true);
      setMessages((all) => [
        ...all,
        { id: uid(), role: "user", text: message, steps: [], orderIds: [] },
        { id: uid(), role: "assistant", text: "", steps: [], orderIds: [], pending: true },
      ]);
      const ac = new AbortController();
      abortRef.current = ac;
      try {
        for await (const ev of streamChat(token, message, convRef.current, ac.signal)) apply(ev);
      } catch (e) {
        if (!ac.signal.aborted) patchLast((m) => ({ ...m, error: e instanceof Error ? e.message : "Connection lost" }));
      } finally {
        patchLast((m) => ({ ...m, pending: false }));
        setBusy(false);
        boxRef.current?.focus();
      }
    },
    [apply, busy, patchLast, token],
  );

  function stop() {
    abortRef.current?.abort();
  }

  const lastIndex = messages.length - 1;

  return (
    <section className="chat" aria-label="Chat with Genie">
      <div className="messages" role="log" aria-live="polite">
        {messages.length === 0 && (
          <div className="intro">
            <h2>What are you hungry for?</h2>
            <p>
              Tell Genie in your own words. It searches, builds the cart, shows you a preview and only orders after you
              say yes.
            </p>
            <div className="suggestions">
              {SUGGESTIONS.map((s) => (
                <button key={s} className="suggest" onClick={() => send(s)}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, idx) => {
          if (m.role === "user")
            return (
              <div key={m.id} className="msg user">
                <div className="bubble">{m.text}</div>
              </div>
            );
          const previewStep = [...m.steps].reverse().find((s) => s.name === "preview_order" && s.status === "ok");
          const preview = previewStep?.result as Preview | undefined;
          const placed = m.steps.some((s) => s.name === "place_order" && s.status === "ok");
          const showPreview = !!preview && !placed;
          return (
            <div key={m.id} className="msg genie">
              <div className="avatar" aria-hidden>
                G
              </div>
              <div className="body">
                <ToolTrace steps={m.steps} />
                {m.text && (
                  <div className="bubble">
                    <RichText text={m.text} />
                  </div>
                )}
                {m.pending && !m.text && m.steps.every((s) => s.status !== "running") && (
                  <div className="bubble thinking" aria-label="Genie is thinking">
                    <span />
                    <span />
                    <span />
                  </div>
                )}
                {showPreview && (
                  <PreviewCard
                    preview={preview}
                    active={idx === lastIndex && !busy}
                    onYes={() => send("yes")}
                    onChange={() => {
                      setInput("Change ");
                      boxRef.current?.focus();
                    }}
                  />
                )}
                {m.orderIds.map((id) => (
                  <OrderTracker key={id} orderId={id} token={token} onChange={(_o: Order) => onOrderPlaced()} />
                ))}
                {m.error && <p className="error">{m.error}</p>}
                {m.meta && (
                  <p className="foot">
                    {m.meta.llm_calls} model calls &middot; {m.meta.tool_calls} tool calls &middot;{" "}
                    {(m.meta.latency_ms / 1000).toFixed(1)}s &middot;{" "}
                    {m.meta.usage.input_tokens + m.meta.usage.output_tokens} tokens &middot; ${m.meta.usage.cost_usd.toFixed(4)} &middot;{" "}
                    {m.meta.model}
                  </p>
                )}
              </div>
            </div>
          );
        })}
        <div ref={endRef} />
      </div>

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          send(input);
        }}
      >
        <textarea
          ref={boxRef}
          rows={1}
          value={input}
          placeholder="Ask Genie to order something..."
          aria-label="Message"
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send(input);
            }
          }}
        />
        {busy ? (
          <button type="button" className="ghost" onClick={stop}>
            Stop
          </button>
        ) : (
          <button type="submit" className="primary" disabled={!input.trim()}>
            Send
          </button>
        )}
      </form>
    </section>
  );
}