"use client";

import { useEffect, useState } from "react";
import ChatApp from "@/components/ChatApp";
import Welcome from "@/components/Welcome";

export const TOKEN_KEY = "twiggy.token";

export default function Home() {
  // undefined = still reading localStorage, null = signed out
  const [token, setToken] = useState<string | null | undefined>(undefined);

  useEffect(() => {
    try {
      setToken(localStorage.getItem(TOKEN_KEY));
    } catch {
      setToken(null);
    }
  }, []);

  const signIn = (t: string) => {
    try {
      localStorage.setItem(TOKEN_KEY, t);
    } catch {
      /* private mode: stay signed in for this tab only */
    }
    setToken(t);
  };

  const signOut = () => {
    try {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem("twiggy.conv");
    } catch {
      /* ignore */
    }
    setToken(null);
  };

  if (token === undefined) return null;
  if (!token) return <Welcome onAuthed={signIn} />;
  return <ChatApp token={token} onSignOut={signOut} />;
}