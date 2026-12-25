/** Time of day and weather: shown as suggestions in the hero and sent to Genie as a hint. */
export const CITY_COORDS: Record<string, [number, number]> = {
  Bengaluru: [12.9716, 77.5946],
  Mumbai: [19.076, 72.8777],
  Delhi: [28.6139, 77.209],
  Hyderabad: [17.385, 78.4867],
  Chennai: [13.0827, 80.2707],
  Pune: [18.5204, 73.8567],
};

export type Weather = { temp: number; label: string; emoji: string; rainy: boolean; hot: boolean; cold: boolean };

const CODES: [number[], string, string][] = [
  [[0], "clear sky", "\u2600\uFE0F"],
  [[1, 2], "partly cloudy", "\u26C5"],
  [[3], "overcast", "\u2601\uFE0F"],
  [[45, 48], "foggy", "\u{1F32B}\uFE0F"],
  [[51, 53, 55, 56, 57], "drizzle", "\u{1F326}\uFE0F"],
  [[61, 63, 65, 66, 67, 80, 81, 82], "rain", "\u{1F327}\uFE0F"],
  [[71, 73, 75, 77, 85, 86], "snow", "\u2744\uFE0F"],
  [[95, 96, 99], "thunderstorm", "\u26C8\uFE0F"],
];

export async function fetchWeather(city: string, signal?: AbortSignal): Promise<Weather | null> {
  const at = CITY_COORDS[city];
  if (!at) return null;
  try {
    const url = `https://api.open-meteo.com/v1/forecast?latitude=${at[0]}&longitude=${at[1]}&current=temperature_2m,weather_code&timezone=auto`;
    const res = await fetch(url, { signal });
    if (!res.ok) return null;
    const cur = (await res.json()).current;
    const code = Number(cur.weather_code);
    const hit = CODES.find(([codes]) => codes.includes(code));
    const temp = Math.round(Number(cur.temperature_2m));
    return {
      temp,
      label: hit?.[1] ?? "mild",
      emoji: hit?.[2] ?? "\u{1F324}\uFE0F",
      rainy: [51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99].includes(code),
      hot: temp >= 33,
      cold: temp <= 16,
    };
  } catch {
    return null; // weather is a nice-to-have; never block the app on it
  }
}

export type Part = "morning" | "afternoon" | "evening" | "night";
export function dayPart(d = new Date()): Part {
  const h = d.getHours();
  if (h >= 5 && h < 11) return "morning";
  if (h >= 11 && h < 16) return "afternoon";
  if (h >= 16 && h < 21) return "evening";
  return "night";
}

export const greeting = (p: Part) =>
  ({ morning: "Good morning", afternoon: "Good afternoon", evening: "Good evening", night: "Hungry late tonight?" })[p];

/** One short line for the model, e.g. "Local time 8:40 PM (evening). Mumbai: 27C, rain." */
export function situationText(city: string, w: Weather | null, d = new Date()): string {
  const time = d.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
  return `Local time ${time} (${dayPart(d)}).` + (w ? ` ${city}: ${w.temp}C, ${w.label}.` : "");
}

export type Suggestion = { emoji: string; title: string; prompt: string };

export function suggestions(diet: string, part: Part, w: Weather | null): Suggestion[] {
  const out: Suggestion[] = [];
  if (w?.rainy) out.push({ emoji: "\u2614", title: "Rainy-day comfort", prompt: "It is raining. Suggest something hot and comforting" });
  else if (w?.hot) out.push({ emoji: "\u{1F9CA}", title: "Beat the heat", prompt: "It is hot outside. Something cool and light please" });
  else if (w?.cold) out.push({ emoji: "\u{1F9E3}", title: "Warm me up", prompt: "It is cold. Something warm and filling" });
  const byPart: Record<Part, Suggestion> = {
    morning: { emoji: "\u{1F305}", title: "Breakfast", prompt: "Breakfast for one, something light" },
    afternoon: { emoji: "\u{1F371}", title: "A light lunch", prompt: "A light lunch for one, nothing heavy" },
    evening: { emoji: "\u2615", title: "Evening snacks", prompt: "Evening snacks and chai under 300" },
    night: { emoji: "\u{1F319}", title: "Late-night bite", prompt: "A late-night bite, quick delivery please" },
  };
  out.push(byPart[part]);
  out.push({ emoji: "\u{1F336}\uFE0F", title: "Spicy, under \u20B9300", prompt: "Order something spicy under 300 that arrives in 30 minutes" });
  out.push(
    diet === "nonveg"
      ? { emoji: "\u{1F35B}", title: "Chicken biryani for two", prompt: "Chicken biryani for two" }
      : { emoji: "\u{1F35B}", title: "Paneer biryani for two", prompt: "Paneer biryani for two" },
  );
  out.push({ emoji: "\u2728", title: "Surprise me", prompt: "Something nice" });
  return out.slice(0, 6);
}

export const HINGLISH: string[] = [
  "Kuch spicy khilao, 300 ke andar",
  "Ek veg thali chahiye",
  "Mujhe kuch meetha do",
  "Chai aur samosa mil jayega?",
];