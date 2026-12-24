import { Fragment } from "react";

/** A tiny renderer for the model's light markdown: **bold**, `code`, bullets and line breaks.
 *  No HTML is ever injected: everything goes through React text nodes. */
function inline(text: string, keyBase: string) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((p, i) => {
    if (p.startsWith("**") && p.endsWith("**") && p.length > 4) return <strong key={`${keyBase}${i}`}>{p.slice(2, -2)}</strong>;
    if (p.startsWith("`") && p.endsWith("`") && p.length > 2) return <code key={`${keyBase}${i}`}>{p.slice(1, -1)}</code>;
    return <Fragment key={`${keyBase}${i}`}>{p}</Fragment>;
  });
}

export default function RichText({ text }: { text: string }) {
  const lines = text.split("\n");
  const blocks: React.ReactNode[] = [];
  let bullets: string[] = [];

  const flush = (k: number) => {
    if (bullets.length) {
      blocks.push(
        <ul key={`ul${k}`}>
          {bullets.map((b, i) => (
            <li key={i}>{inline(b, `b${k}-${i}-`)}</li>
          ))}
        </ul>,
      );
      bullets = [];
    }
  };

  lines.forEach((line, i) => {
    const m = line.match(/^\s*(?:[*\-\u2022]|\d+\.)\s+(.*)$/);
    if (m) {
      bullets.push(m[1]);
      return;
    }
    flush(i);
    if (line.trim()) blocks.push(<p key={`p${i}`}>{inline(line, `l${i}-`)}</p>);
  });
  flush(lines.length);
  return <div className="rich">{blocks}</div>;
}