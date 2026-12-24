"use client";

import { Preview, rupees } from "@/lib/api";

export default function PreviewCard({
  preview,
  active,
  onYes,
  onChange,
}: {
  preview: Preview;
  active: boolean;
  onYes: () => void;
  onChange: () => void;
}) {
  return (
    <div className="preview card">
      <div className="preview-head">
        <strong>Order preview</strong>
        <span>{preview.restaurant_name}</span>
      </div>
      <ul className="lines">
        {preview.items.map((i) => (
          <li key={i.dish_id}>
            <span>
              {i.quantity} &times; {i.name}
            </span>
            <span>{rupees(i.line_total)}</span>
          </li>
        ))}
      </ul>
      <div className="total">
        <span>Total</span>
        <strong>{rupees(preview.total)}</strong>
      </div>
      <div className="meta">
        <span>About {preview.eta_minutes} min</span>
        <span>To: {preview.delivery_address}</span>
        {!preview.within_budget && <span className="warn">Above your {rupees(preview.budget)} budget</span>}
        {preview.requires_high_value_confirmation && <span className="warn">Above {rupees(2000)}: I will ask you to confirm the amount</span>}
      </div>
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
    </div>
  );
}