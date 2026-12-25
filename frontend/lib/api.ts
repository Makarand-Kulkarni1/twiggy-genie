export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

// ------------------------------------------------------------------ types (mirror the API)
export type Profile = {
  id: number;
  email: string | null;
  name: string;
  diet: string;
  allergens: string[];
  city: string;
  address: string;
  budget: number;
};

export type ProfileInput = {
  diet: string;
  allergens: string[];
  city: string;
  address: string;
  budget: number;
};

export type CartLine = {
  dish_id: string;
  name: string;
  veg_type: string;
  allergens: string[];
  quantity: number;
  unit_price: number;
  line_total: number;
};

export type Cart = {
  restaurant_id: string | null;
  restaurant_name: string | null;
  items: CartLine[];
  item_count: number;
  subtotal: number;
  eta_minutes: number | null;
  budget: number;
  over_budget: boolean;
  warnings: string[];
};

export type Preview = {
  confirmation_id: string;
  expires_at: string;
  restaurant_name: string;
  items: CartLine[];
  item_count: number;
  total: number;
  eta_minutes: number;
  delivery_address: string;
  budget: number;
  within_budget: boolean;
  requires_high_value_confirmation: boolean;
  warnings: string[];
};

export type Order = {
  id: string;
  status: string;
  restaurant_id: string;
  restaurant_name: string;
  items: { dish_id: string; name: string; quantity: number; unit_price: number; line_total: number }[];
  total: number;
  delivery_address: string;
  placed_at: string;
  eta_minutes: number;
  minutes_elapsed: number;
  minutes_remaining: number;
  can_cancel: boolean;
  history: { status: string; at: string }[];
};

export type DoneMeta = {
  usage: { input_tokens: number; output_tokens: number; cost_usd: number };
  tool_calls: number;
  llm_calls: number;
  model: string;
  llm_ms: number;
  tool_ms: number;
  latency_ms: number;
};

export type Dish = {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  eta_minutes: number;
  allowed: boolean;
  blocked_reasons: string[];
};

export type Restaurant = { id: string; name: string; cuisine: string; city: string; rating: number; eta_minutes: number };
export type SearchHit = Restaurant & { top_dishes: Dish[] };
export type SearchResult = { results: SearchHit[]; total_matches: number; hidden_unsafe_dishes: number };
export type MenuResult = { restaurant: Restaurant; dishes: Dish[] };

export type ChatEvent =
  | { type: "conversation"; id: string }
  | { type: "text"; delta: string }
  | { type: "tool_call"; id: string; name: string; args: Record<string, unknown> }
  | { type: "tool_result"; id: string; name: string; is_error: boolean; guardrail?: string | null; result: unknown }
  | { type: "cart"; cart: Cart }
  | ({ type: "done" } & DoneMeta)
  | { type: "error"; message: string };

export type OrderEvent = { type: "order"; order: Order } | { type: "error"; message: string };

// ------------------------------------------------------------------ fetch helpers
export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function failure(res: Response): Promise<ApiError> {
  let message = `Request failed (${res.status})`;
  let code: string | undefined;
  try {
    const body = await res.json();
    if (body?.error?.message) {
      message = body.error.message;
      code = body.error.code;
    } else if (typeof body?.detail === "string") {
      message = body.detail;
    } else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
      message = String(body.detail[0].msg);
    }
  } catch {
    /* not JSON */
  }
  return new ApiError(message, res.status, code);
}

export async function api<T>(path: string, token: string | null, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`${API_URL}${path}`, { ...init, headers: { ...headers, ...(init.headers as object) } });
  if (!res.ok) throw await failure(res);
  return res.json() as Promise<T>;
}

/** Reads a Server-Sent Events response and yields each `data: {json}` line as an object. */
async function* sse<T>(path: string, token: string, init: RequestInit): AsyncGenerator<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
  });
  if (!res.ok || !res.body) throw await failure(res);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let cut: number;
      while ((cut = buffer.indexOf("\n\n")) !== -1) {
        const block = buffer.slice(0, cut);
        buffer = buffer.slice(cut + 2);
        const data = block
          .split("\n")
          .filter((l) => l.startsWith("data: "))
          .map((l) => l.slice(6))
          .join("");
        if (data) yield JSON.parse(data) as T;
      }
    }
  } finally {
    reader.cancel().catch(() => {});
  }
}

export function streamChat(
  token: string,
  message: string,
  conversationId: string | null,
  signal: AbortSignal,
  context?: string,
) {
  return sse<ChatEvent>("/api/chat", token, {
    method: "POST",
    body: JSON.stringify({ message, conversation_id: conversationId, context: context || undefined }),
    signal,
  });
}

export function streamOrder(token: string, orderId: string, signal: AbortSignal) {
  return sse<OrderEvent>(`/api/orders/${orderId}/stream`, token, { method: "GET", signal });
}

// ------------------------------------------------------------------ small formatting helpers
export const rupees = (n: number) => `\u20B9${n.toLocaleString("en-IN")}`;
export const DIETS = [
  { value: "veg", label: "Vegetarian" },
  { value: "eggetarian", label: "Eggetarian" },
  { value: "jain", label: "Jain" },
  { value: "nonveg", label: "Non-vegetarian" },
];
export const ALLERGENS = ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"];
export const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
export const allergenLabel = (a: string) => a.replace("_", " ");