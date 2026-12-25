"use client";

import { Preview, Profile, rupees, allergenLabel, DIETS } from "@/lib/api";
import { dishArt } from "@/lib/dishart";
import { Check, Shield } from "./Icons";

export default function PreviewCard({
  preview,
  profile,
  active,
  onYes,
  onChange,
}: {
  preview: Preview;
  profile: Profile | null;
  active: boolean;
  onYes: () => void;
  onChange: () => void;
}) {
  const dietLabel = DIETS.find((d) => d.value === profile?.diet)?.label ?? profile?.diet ?? "your diet";
  const allergens = profile?.allergens ?? [];
  return (
    <section className="ticket" aria-label="Order preview">
      <header className="ticket-head">
        <div>
          <span className="eyebrow">Order preview</span>
          <h4>{preview.restaurant_name}</h4>
        </div>
        <span className="eta">{preview.eta_minutes} min</span>
      </header>

      <ul className="ticket-lines">
        {preview.items.map((i) => (
          <li key={i.dish_id}>
            <span className="emo" aria-hidden>{dishArt(i.name).emoji}</span>
            <span className="grow">
              {i.quantity} &times; {i.name}
            </span>
            <span>{rupees(i.line_total)}</span>
          </li>
        ))}
      </ul>

      <div className="ticket-total">
        <span>Total</span>
        <strong>{rupees(preview.total)}</strong>
      </div>

      <ul className="checks">
        <li className="ok"><Shield size={14} /> Matches your diet ({dietLabel})</li>
        {allergens.length > 0 && (
          <li className="ok"><Check size={14} /> No {allergens.map(allergenLabel).join(", ")} in any item</li>
        )}
        <li className={preview.within_budget ? "ok" : "warn"}>
          {preview.within_budget ? <Check size={14} /> : "!"} {preview.within_budget ? `Within your ${rupees(preview.budget)} budget` : `Above your ${rupees(preview.budget)} budget`}
        </li>
        {preview.requires_high_value_confirmation && (
          <li className="warn">! Above {rupees(2000)}: Genie will ask you to confirm the amount</li>
        )}
      </ul>
      <p className="deliver">Delivering to {preview.delivery_address}</p>

      {active && (
        <div className="actions">
          <button className="primary" onClick={onYes}>
            Yes, place order
          </button>
          <button className="ghost" onClick={onChange}>
            Change something
          </button>
        </div>
      )}
    </section>
  );
}