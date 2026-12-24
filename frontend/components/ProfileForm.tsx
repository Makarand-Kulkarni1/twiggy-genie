"use client";

import { ALLERGENS, CITIES, DIETS, ProfileInput, allergenLabel } from "@/lib/api";

export default function ProfileForm({
  value,
  onChange,
}: {
  value: ProfileInput;
  onChange: (v: ProfileInput) => void;
}) {
  const set = <K extends keyof ProfileInput>(k: K, v: ProfileInput[K]) => onChange({ ...value, [k]: v });
  const toggle = (a: string) =>
    set("allergens", value.allergens.includes(a) ? value.allergens.filter((x) => x !== a) : [...value.allergens, a]);

  return (
    <div className="form">
      <label>
        Diet
        <select value={value.diet} onChange={(e) => set("diet", e.target.value)}>
          {DIETS.map((d) => (
            <option key={d.value} value={d.value}>
              {d.label}
            </option>
          ))}
        </select>
      </label>

      <div className="field">
        <span className="label">Allergies (never added to your cart)</span>
        <div className="chips">
          {ALLERGENS.map((a) => (
            <button
              type="button"
              key={a}
              className={`chip ${value.allergens.includes(a) ? "on" : ""}`}
              aria-pressed={value.allergens.includes(a)}
              onClick={() => toggle(a)}
            >
              {allergenLabel(a)}
            </button>
          ))}
        </div>
      </div>

      <div className="row">
        <label>
          City
          <select value={value.city} onChange={(e) => set("city", e.target.value)}>
            {CITIES.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Budget per order (&#8377;)
          <input
            type="number"
            min={1}
            value={value.budget}
            onChange={(e) => set("budget", Math.max(1, Number(e.target.value) || 1))}
          />
        </label>
      </div>

      <label>
        Delivery address
        <input
          value={value.address}
          placeholder="Flat, street, landmark"
          onChange={(e) => set("address", e.target.value)}
        />
      </label>
    </div>
  );
}