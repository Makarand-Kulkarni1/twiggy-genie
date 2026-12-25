"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** Minimal typings for the browser's Web Speech API (Chrome, Edge and Safari; not Firefox). */
type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  start(): void;
  stop(): void;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
};
type RecognitionCtor = new () => Recognition;

export type VoiceLang = "en-IN" | "hi-IN";

function ctor(): RecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

/** Push-to-talk dictation: the words land in the message box and the user presses send. */
export function useVoiceInput(onText: (text: string) => void, onError: (message: string) => void) {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [lang, setLang] = useState<VoiceLang>("en-IN");
  const rec = useRef<Recognition | null>(null);

  useEffect(() => setSupported(ctor() !== null), []);
  useEffect(() => () => rec.current?.stop(), []);

  const stop = useCallback(() => rec.current?.stop(), []);

  const start = useCallback(() => {
    const C = ctor();
    if (!C) return;
    const r = new C();
    r.lang = lang;
    r.interimResults = true;
    r.continuous = false;
    r.onresult = (e) => {
      let text = "";
      for (let i = 0; i < e.results.length; i++) text += e.results[i][0].transcript;
      onText(text);
    };
    r.onerror = (e) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") onError("Microphone access was blocked in the browser.");
      else if (e.error === "audio-capture") onError("No working microphone found. Check that one is connected and chosen in Chrome's microphone settings.");
      else if (e.error === "network") onError("Voice input needs a connection to Chrome's speech service. Try again, or type instead.");
      else if (e.error !== "no-speech" && e.error !== "aborted") onError("Voice input stopped (" + e.error + ").");
    };
    r.onend = () => setListening(false);
    rec.current = r;
    setListening(true);
    try {
      r.start();
    } catch {
      setListening(false);
    }
  }, [lang, onText, onError]);

  return { supported, listening, lang, setLang, start, stop };
}

/** Reads Genie's replies aloud (optional). Strips the simple markdown first. */
export function speak(text: string, lang: VoiceLang) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  const clean = text.replace(/[*_`#>]/g, "").replace(/\s+/g, " ").trim();
  if (!clean) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(clean);
  u.lang = lang;
  window.speechSynthesis.speak(u);
}

export function stopSpeaking() {
  if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.cancel();
}