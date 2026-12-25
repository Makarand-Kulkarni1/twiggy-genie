"use client";

import { createContext, useCallback, useContext, useRef, useState } from "react";

type Kind = "info" | "success" | "error";
type Toast = { id: number; kind: Kind; text: string };
type Push = (text: string, kind?: Kind, dedupeKey?: string) => void;

const Ctx = createContext<Push>(() => {});

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const seen = useRef<Map<string, number>>(new Map());
  const counter = useRef(0);

  const push = useCallback<Push>((text, kind = "info", dedupeKey) => {
    if (dedupeKey) {
      // the same event can be announced by two trackers (chat and orders tab): show it once
      const last = seen.current.get(dedupeKey);
      if (last && Date.now() - last < 15000) return;
      seen.current.set(dedupeKey, Date.now());
    }
    const id = ++counter.current;
    setToasts((t) => [...t.slice(-3), { id, kind, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4500);
  }, []);

  return (
    <Ctx.Provider value={push}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`}>
            {t.text}
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}

export const useToast = () => useContext(Ctx);