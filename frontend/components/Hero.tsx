"use client";

import { Part, Suggestion, Weather, greeting, HINGLISH } from "@/lib/situation";

export default function Hero({
  part,
  city,
  weather,
  items,
  onPick,
}: {
  part: Part;
  city: string;
  weather: Weather | null;
  items: Suggestion[];
  onPick: (text: string) => void;
}) {
  return (
    <div className="hero-chat">
      <span className="orb" aria-hidden />
      <h2>{greeting(part)}. What are you hungry for?</h2>
      <p>
        Tell Genie in your own words, in English, Hindi or Hinglish. It searches real menus, respects your diet and
        allergies, and orders only after you say yes.
      </p>
      {weather && (
        <div className="weather" title="Genie uses the time and weather to suggest food">
          <span aria-hidden>{weather.emoji}</span> {weather.temp}&deg;C, {weather.label} in {city}
        </div>
      )}
      <div className="suggest-grid">
        {items.map((s) => (
          <button key={s.title} className="suggest" onClick={() => onPick(s.prompt)}>
            <span className="suggest-emoji" aria-hidden>{s.emoji}</span>
            <span>
              <strong>{s.title}</strong>
              <small>{s.prompt}</small>
            </span>
          </button>
        ))}
      </div>
      <div className="hinglish" aria-label="Hinglish examples">
        {HINGLISH.map((h) => (
          <button key={h} className="chip" onClick={() => onPick(h)}>
            {h}
          </button>
        ))}
      </div>
    </div>
  );
}