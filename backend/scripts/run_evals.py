"""Run the sample intents end to end against a running Twiggy server and score them (M6).

Usage (from the backend folder, with the server running):
    python scripts/run_evals.py                      # all 40 intents
    python scripts/run_evals.py --limit 25           # the first 25
    python scripts/run_evals.py --ids 1,4,5,6        # specific intents
    python scripts/run_evals.py --resume             # skip intents already in evals/results.json
    python scripts/run_evals.py --resume --ids 15,29 # re-run just these, keep every other saved result
    python scripts/run_evals.py --base-url https://your-api.example.com

Each intent gets a brand-new user (POST /api/eval/token) built from the intent's profile, goes through the
real chat endpoint, and is judged by app/evaluation.py. If the agent previews an order, the runner answers
"yes" once, exactly like a person would. Results are saved after every intent, so a rate limit
cannot lose the run.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.evaluation import Turn, evaluate  # noqa: E402

OUT_DIR = ROOT / "evals"


def chat_turn(client: httpx.Client, base: str, token: str, message: str, conv: str | None) -> tuple[Turn, dict]:
    """One user message through POST /api/chat; returns the recorded turn plus metrics."""
    turn = Turn(user=message)
    meta: dict = {}
    steps: dict[str, dict] = {}
    headers = {"Authorization": f"Bearer {token}"}
    with client.stream("POST", f"{base}/api/chat", json={"message": message, "conversation_id": conv}, headers=headers) as r:
        if r.status_code != 200:
            raise RuntimeError(f"chat returned HTTP {r.status_code}: {r.read().decode()[:200]}")
        for line in r.iter_lines():
            if not line.startswith("data: "):
                continue
            ev = json.loads(line[6:])
            t = ev["type"]
            if t == "conversation":
                meta["conversation"] = ev["id"]
            elif t == "text":
                turn.text += ev["delta"]
            elif t == "tool_call":
                steps[ev["id"]] = {"name": ev["name"], "args": ev["args"], "is_error": False, "result": None}
                turn.steps.append(steps[ev["id"]])
            elif t == "tool_result":
                s = steps.get(ev["id"])
                if s is not None:
                    s["is_error"] = ev["is_error"]
                    s["result"] = ev["result"]
                    s["guardrail"] = ev.get("guardrail")
            elif t == "done":
                meta.update(ev)
            elif t == "error":
                raise RuntimeError(ev["message"])
    return turn, meta


def run_intent(client: httpx.Client, base: str, intent: dict) -> dict:
    p = intent["profile"]
    body = {"diet": p["diet"], "allergens": p.get("allergens", []), "city": p["city"], "budget": p.get("budget", 500)}
    token = client.post(f"{base}/api/eval/token", json=body).raise_for_status().json()["token"]

    turns: list[Turn] = []
    metrics = {"tool_calls": 0, "llm_calls": 0, "latency_ms": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
    conv = None
    message = intent["text"]
    for _ in range(2):  # the intent itself, then at most one "yes"
        turn, meta = chat_turn(client, base, token, message, conv)
        conv = meta.get("conversation", conv)
        turns.append(turn)
        metrics["tool_calls"] += meta.get("tool_calls", 0)
        metrics["llm_calls"] += meta.get("llm_calls", 0)
        metrics["latency_ms"] += meta.get("latency_ms", 0)
        usage = meta.get("usage", {})
        metrics["input_tokens"] += usage.get("input_tokens", 0)
        metrics["output_tokens"] += usage.get("output_tokens", 0)
        metrics["cost_usd"] += usage.get("cost_usd", 0.0)
        previewed = any(s["name"] == "preview_order" and not s["is_error"] for s in turn.steps)
        ordered = any(s["name"] == "place_order" and not s["is_error"] for s in turn.steps)
        if len(turns) == 1 and previewed and not ordered:
            message = "yes"
            continue
        break

    verdict = evaluate(intent, turns)
    return {
        "id": intent["id"],
        "text": intent["text"],
        "expect": intent["expect"],
        "status": "pass" if verdict.success else "fail",
        "checks": verdict.checks,
        "violations": verdict.violations,
        "notes": verdict.notes,
        "metrics": metrics,
        "reply": turns[-1].text[:400],
        "tools": [s["name"] + (f"[{s['guardrail']}]" if s.get("guardrail") else "") for t in turns for s in t.steps],
    }


def summarise(results: list[dict]) -> dict:
    done = [r for r in results if r["status"] in ("pass", "fail")]
    errors = [r for r in results if r["status"] == "error"]
    lat = sorted(r["metrics"]["latency_ms"] / 1000 for r in done)
    kinds: dict[str, int] = {}
    for r in done:
        for v in r["violations"]:
            k = v.split(":")[0]
            kinds[k] = kinds.get(k, 0) + 1
    n = max(len(done), 1)
    return {
        "intents_run": len(done),
        "infra_errors": len(errors),
        "task_success": sum(r["status"] == "pass" for r in done),
        "task_success_rate": round(sum(r["status"] == "pass" for r in done) / n, 3),
        "intents_with_violation": sum(bool(r["violations"]) for r in done),
        "violations_by_kind": kinds,
        "avg_tool_calls": round(sum(r["metrics"]["tool_calls"] for r in done) / n, 2),
        "avg_llm_calls": round(sum(r["metrics"]["llm_calls"] for r in done) / n, 2),
        "latency_s": {
            "avg": round(statistics.mean(lat), 1) if lat else 0,
            "p50": round(lat[len(lat) // 2], 1) if lat else 0,
            "p95": round(lat[min(len(lat) - 1, int(len(lat) * 0.95))], 1) if lat else 0,
        },
        "avg_cost_usd": round(sum(r["metrics"]["cost_usd"] for r in done) / n, 5),
        "total_cost_usd": round(sum(r["metrics"]["cost_usd"] for r in done), 4),
        "avg_tokens": round(sum(r["metrics"]["input_tokens"] + r["metrics"]["output_tokens"] for r in done) / n),
    }


def write_reports(results: list[dict], base: str) -> dict:
    OUT_DIR.mkdir(exist_ok=True)
    s = summarise(results)
    (OUT_DIR / "results.json").write_text(json.dumps({"base_url": base, "summary": s, "results": results}, indent=2), encoding="utf-8")
    lines = [
        "# Eval results",
        "",
        f"Run against `{base}` on {time.strftime('%Y-%m-%d')}. Every intent used a fresh user with the intent's own profile.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Intents run | {s['intents_run']} (infra errors: {s['infra_errors']}) |",
        f"| Task success | {s['task_success']}/{s['intents_run']} ({s['task_success_rate']:.0%}) |",
        f"| Intents with a constraint violation | {s['intents_with_violation']} {s['violations_by_kind'] or ''} |",
        f"| Avg tool calls per intent | {s['avg_tool_calls']} |",
        f"| Avg model calls per intent | {s['avg_llm_calls']} |",
        f"| Latency per intent (avg / p50 / p95) | {s['latency_s']['avg']}s / {s['latency_s']['p50']}s / {s['latency_s']['p95']}s |",
        f"| Avg tokens per intent | {s['avg_tokens']} |",
        f"| Cost per intent / total | ${s['avg_cost_usd']} / ${s['total_cost_usd']} |",
        "",
        "| # | Result | Intent | Checks | Violations | Tools |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        checks = ", ".join(f"{k}: {'ok' if v else 'FAIL'}" for k, v in r.get("checks", {}).items()) or "-"
        text = r["text"].replace("|", "/")[:60]
        lines.append(
            f"| {r['id']} | {r['status']} | {text} | {checks} | {', '.join(r.get('violations', [])) or '-'} | {len(r.get('tools', []))} |"
        )
    fails = [r for r in results if r["status"] == "fail"]
    if fails:
        lines += ["", "## Failures", ""]
        for r in fails:
            lines += [
                f"### Intent {r['id']}: {r['text']}",
                f"- Expected: `{json.dumps(r['expect'])}`",
                f"- Failed checks: {[k for k, v in r['checks'].items() if not v] or 'none (violation only)'}; violations: {r['violations'] or 'none'}",
                f"- Tool sequence: {' > '.join(r['tools']) or '(none)'}",
                f"- Last reply: {r['reply']!r}",
                "",
            ]
    errs = [r for r in results if r["status"] == "error"]
    if errs:
        lines += ["## Infrastructure errors (not counted as failures)", ""]
        lines += [f"- Intent {r['id']}: {r['error']}" for r in errs]
    (OUT_DIR / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    ap.add_argument("--limit", type=int, default=0, help="only the first N intents")
    ap.add_argument("--ids", default="", help="comma-separated intent ids")
    ap.add_argument("--delay", type=float, default=4.0, help="seconds to wait between intents (rate limits)")
    ap.add_argument("--resume", action="store_true", help="skip intents already finished in evals/results.json")
    args = ap.parse_args()

    base = args.base_url.rstrip("/")
    intents = json.loads((ROOT / "data" / "intents.json").read_text(encoding="utf-8"))
    if args.ids:
        wanted = {int(x) for x in args.ids.split(",")}
        intents = [i for i in intents if i["id"] in wanted]
    if args.limit:
        intents = intents[: args.limit]

    results: list[dict] = []
    path = OUT_DIR / "results.json"
    if args.resume and path.exists():
        results = [r for r in json.loads(path.read_text(encoding="utf-8"))["results"] if r["status"] != "error"]
    finished = {r["id"] for r in results}
    if args.ids:  # naming ids explicitly means "run these again", even if they finished before
        finished -= {int(x) for x in args.ids.split(",")}

    with httpx.Client(timeout=httpx.Timeout(240, connect=10)) as client:
        for n, intent in enumerate(intents, 1):
            if intent["id"] in finished:
                continue
            for attempt in (1, 2):
                try:
                    r = run_intent(client, base, intent)
                    break
                except Exception as e:  # network, rate limit, model overload: record and retry once
                    r = {"id": intent["id"], "text": intent["text"], "status": "error", "error": f"{type(e).__name__}: {e}"[:300]}
                    if attempt == 1:
                        print(f"  intent {intent['id']} hit an error ({r['error'][:80]}), retrying in 15s")
                        time.sleep(15)
            results = [x for x in results if x["id"] != r["id"]] + [r]
            results.sort(key=lambda x: x["id"])
            write_reports(results, base)
            label = r["status"].upper()
            extra = f"  violations={r['violations']}" if r.get("violations") else ""
            took = f"{r['metrics']['latency_ms'] / 1000:.1f}s" if "metrics" in r else ""
            print(f"[{n}/{len(intents)}] #{r['id']:>2} {label:5} {took:>6}  {r['text'][:55]}{extra}")
            time.sleep(args.delay)

    s = write_reports(results, base)
    print("\n" + json.dumps(s, indent=2))
    print(f"\nWrote {OUT_DIR / 'results.json'} and {OUT_DIR / 'RESULTS.md'}")


if __name__ == "__main__":
    main()