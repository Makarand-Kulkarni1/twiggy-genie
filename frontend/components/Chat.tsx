"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, Cart, ChatEvent, DoneMeta, MenuResult, Order, Preview, Profile, SearchResult, streamChat } from "@/lib/api";
import { Part, Suggestion, Weather } from "@/lib/situation";
import { useToast } from "@/lib/toast";
import { speak, stopSpeaking, useVoiceInput } from "@/lib/voice";
import DishCards, { Pick } from "./DishCards";
import Hero from "./Hero";
import { Mic, Send, Speaker, SpeakerOff, Stop } from "./Icons";
import OrderTracker from "./OrderTracker";
import PreviewCard from "./PreviewCard";
import RichText from "./RichText";
import ToolTrace, { Step, TOOL_META } from "./ToolTrace";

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
    if (r.role === "tool_call") cur.steps.push({ id: uid(), name: r.name ?? "tool", args: r.args ?? {}, status: "running" });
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
  for (const m of out) for (const s of m.steps) if (s.status === "running") s.status = "error";
  return out;
}

/** The dishes Genie found in this message (latest search or menu), allowed ones first. */
function picksOf(steps: Step[]): Pick[] {
  const last = [...steps].reverse().find((s) => (s.name === "search_restaurants" || s.name === "get_menu") && s.status === "ok");
  if (!last) return [];
  let picks: Pick[] = [];
  if (last.name === "search_restaurants") {
    const r = last.result as SearchResult;
    picks = (r?.results ?? []).flatMap((h) => h.top_dishes.map((dish) => ({ dish, restaurant: h.name })));
  } else {
    const r = last.result as MenuResult;
    picks = (r?.dishes ?? []).map((dish) => ({ dish, restaurant: r.restaurant?.name ?? "" }));
  }
  return picks.sort((a, b) => Number(b.dish.allowed) - Number(a.dish.allowed) || b.dish.rating - a.dish.rating).slice(0, 8);
}

/** Shown while the free server wakes up: nothing has arrived after a few seconds. */
function ColdNote() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), 7000);
    return () => clearTimeout(t);
  }, []);
  return slow ? <p className="cold">Waking up the kitchen... the free server sleeps when idle, this can take up to a minute.</p> : null;
}

export default function Chat({
  token,
  profile,
  context,
  part,
  weather,
  suggestionItems,
  onCart,
  onOrderPlaced,
  onMemoryMayChange,
  resetKey,
  injected,
}: {
  token: string;
  profile: Profile | null;
  context: string;
  part: Part;
  weather: Weather | null;
  suggestionItems: Suggestion[];
  onCart: (c: Cart) => void;
  onOrderPlaced: () => void;
  onMemoryMayChange: () => void;
  resetKey: number;
  injected: { id: number; text: string } | null;
}) {
  const toast = useToast();
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [readAloud, setReadAloud] = useState(false);
  const convRef = useRef<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const boxRef = useRef<HTMLTextAreaElement>(null);
  const messagesRef = useRef<Msg[]>([]);
  messagesRef.current = messages;

  const voice = useVoiceInput(setInput, (m) => toast(m, "error"));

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

  // keep the newest content in view, unless the person scrolled up to read
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const near = el.scrollHeight - el.scrollTop - el.clientHeight < 240;
    if (near || messages[messages.length - 1]?.role === "user") el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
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
          patchLast((m) => ({ ...m, steps: [...m.steps, { id: ev.id, name: ev.name, args: ev.args, status: "running" }] }));
          break;
        case "tool_result":
          patchLast((m) => ({
            ...m,
            steps: m.steps.map((s) =>
              s.id === ev.id ? { ...s, status: ev.is_error ? "error" : "ok", guardrail: ev.guardrail ?? null, result: ev.result } : s,
            ),
            orderIds:
              ev.name === "place_order" && !ev.is_error && typeof (ev.result as { id?: string })?.id === "string"
                ? [...m.orderIds, (ev.result as { id: string }).id]
                : m.orderIds,
          }));
          if (ev.name === "place_order" && !ev.is_error) {
            onOrderPlaced();
            onMemoryMayChange();
            toast("Order placed! Track it below.", "success");
          }
          if (ev.guardrail) toast(`Safety rule applied: ${ev.guardrail}`, "info", `guard-${ev.id}`);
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
    [onCart, onOrderPlaced, onMemoryMayChange, patchLast, toast],
  );

  const send = useCallback(
    async (text: string) => {
      const message = text.trim();
      if (!message || busy) return;
      voice.stop();
      stopSpeaking();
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
        for await (const ev of streamChat(token, message, convRef.current, ac.signal, context)) apply(ev);
      } catch (e) {
        if (!ac.signal.aborted) patchLast((m) => ({ ...m, error: e instanceof Error ? e.message : "Connection lost" }));
      } finally {
        patchLast((m) => ({ ...m, pending: false }));
        setBusy(false);
        if (readAloud) {
          const last = messagesRef.current[messagesRef.current.length - 1];
          if (last?.text) speak(last.text, voice.lang);
        }
      }
    },
    [apply, busy, context, patchLast, readAloud, token, voice],
  );

  // a message sent from elsewhere in the app (for example "Review and order" in the cart panel)
  const lastInjected = useRef(0);
  useEffect(() => {
    if (injected && injected.id !== lastInjected.current) {
      lastInjected.current = injected.id;
      void send(injected.text);
    }
  }, [injected, send]);

  const lastIndex = messages.length - 1;
  const quick = useMemo(() => {
    const m = messages[lastIndex];
    if (!m || m.role !== "assistant" || m.pending || busy || m.orderIds.length) return [];
    const hasPreview = m.steps.some((s) => s.name === "preview_order" && s.status === "ok");
    if (hasPreview || !m.text.trim().endsWith("?")) return [];
    return ["Surprise me", "Cheaper options", "Fastest delivery"];
  }, [messages, lastIndex, busy]);

  return (
    <section className="chat" aria-label="Chat with Genie">
      <div className="messages" role="log" aria-live="polite" ref={scroller}>
        {messages.length === 0 && (
          <Hero part={part} city={profile?.city ?? ""} weather={weather} items={suggestionItems} onPick={send} />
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
          const running = [...m.steps].reverse().find((s) => s.status === "running");
          const picks = picksOf(m.steps);
          const waiting = m.pending && (!m.text || running);
          return (
            <div key={m.id} className="msg genie">
              <div className={`avatar ${m.pending ? "live" : ""}`} aria-hidden>
                G
              </div>
              <div className="body">
                <ToolTrace steps={m.steps} />
                {waiting && (
                  <div className="status-line" aria-live="polite">
                    <span className="dots"><i /><i /><i /></span>
                    {running ? (TOOL_META[running.name]?.doing ?? "Working") : "Thinking"}...
                  </div>
                )}
                {m.pending && !m.text && m.steps.length === 0 && <ColdNote />}
                {picks.length > 0 && <DishCards picks={picks} token={token} onCart={onCart} />}
                {m.text && (
                  <div className={`bubble ${m.pending ? "streaming" : ""}`}>
                    <RichText text={m.text} />
                  </div>
                )}
                {showPreview && (
                  <PreviewCard
                    preview={preview}
                    profile={profile}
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
                {idx === lastIndex && quick.length > 0 && (
                  <div className="quick" aria-label="Quick replies">
                    {quick.map((q) => (
                      <button key={q} className="chip" onClick={() => send(q)}>
                        {q}
                      </button>
                    ))}
                  </div>
                )}
                {m.meta && (
                  <p className="foot" title="Per-message model usage">
                    {m.meta.llm_calls} model calls &middot; {m.meta.tool_calls} tool calls &middot; {(m.meta.latency_ms / 1000).toFixed(1)}s &middot;{" "}
                    {m.meta.usage.input_tokens + m.meta.usage.output_tokens} tokens &middot; ${m.meta.usage.cost_usd.toFixed(4)}
                  </p>
                )}
              </div>
            </div>
          );
        })}
      </div>

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          void send(input);
        }}
      >
        {voice.supported && (
          <div className="voice">
            <button
              type="button"
              className={`icon-btn mic ${voice.listening ? "on" : ""}`}
              aria-label={voice.listening ? "Stop listening" : "Speak your order"}
              aria-pressed={voice.listening}
              title={voice.listening ? "Stop listening" : "Speak your order"}
              onClick={() => (voice.listening ? voice.stop() : voice.start())}
            >
              <Mic />
            </button>
            <button
              type="button"
              className="lang"
              aria-label={`Voice language: ${voice.lang === "en-IN" ? "English" : "Hindi"}. Click to switch.`}
              onClick={() => voice.setLang(voice.lang === "en-IN" ? "hi-IN" : "en-IN")}
            >
              {voice.lang === "en-IN" ? "EN" : "\u0939\u093F\u0902"}
            </button>
          </div>
        )}
        <textarea
          ref={boxRef}
          rows={1}
          value={input}
          placeholder={voice.listening ? "Listening..." : "Ask Genie to order..."}
          aria-label="Message"
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send(input);
            }
          }}
        />
        <button
          type="button"
          className={`icon-btn ${readAloud ? "on" : ""}`}
          aria-label={readAloud ? "Stop reading replies aloud" : "Read replies aloud"}
          aria-pressed={readAloud}
          title={readAloud ? "Stop reading replies aloud" : "Read replies aloud"}
          onClick={() => {
            if (readAloud) stopSpeaking();
            setReadAloud(!readAloud);
          }}
        >
          {readAloud ? <Speaker /> : <SpeakerOff />}
        </button>
        {busy ? (
          <button type="button" className="send stop" onClick={() => abortRef.current?.abort()} aria-label="Stop">
            <Stop />
          </button>
        ) : (
          <button type="submit" className="send" disabled={!input.trim()} aria-label="Send">
            <Send />
          </button>
        )}
      </form>
    </section>
  );
}