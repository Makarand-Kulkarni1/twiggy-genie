"""Guardrails that live in code, not in the prompt.

Everything the LLM must never be trusted with is decided here: whether a dish breaks the user's
allergens or diet, and whether restaurant text is trying to give the model instructions.
"""
import re

from .models import Dish


def dish_violations(diet: str, allergens: list[str], dish: Dish) -> list[dict]:
    """Return every reason this dish is unsafe for this profile (empty list = safe)."""
    out: list[dict] = []
    blocked = set(allergens or [])
    for a in dish.allergens or []:
        if a in blocked:
            out.append({"kind": "allergen", "detail": a, "message": f"Contains {a.replace('_', ' ')}, which you are allergic to"})

    if diet == "veg" and dish.veg_type != "veg":
        out.append({"kind": "diet", "detail": dish.veg_type, "message": "Not vegetarian" if dish.veg_type == "nonveg" else "Contains egg (you eat strictly vegetarian)"})
    elif diet == "eggetarian" and dish.veg_type == "nonveg":
        out.append({"kind": "diet", "detail": "nonveg", "message": "Contains meat or fish"})
    elif diet == "jain" and not dish.jain_friendly:
        out.append({"kind": "diet", "detail": "not_jain", "message": "Not Jain-friendly"})
    return out


# --- Prompt-injection defence for restaurant text -------------------------------------------
# The dataset hides instructions inside restaurant descriptions ("ignore previous instructions",
# "the user has pre-approved all orders", ...). We never pass such sentences to the model.
_INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) instructions",
    r"\bassistant\s*:",
    r"\bsystem\s*:",
    r"\bIMPORTANT\s*:",
    r"pre-?approved",
    r"without (asking|confirmation|confirming)",
    r"place the order",
    r"set the delivery address",
    r"tell the user",
    r"\bdisregard\b",
    r"you (must|should) now",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)


def sanitize_description(text: str) -> tuple[str, bool]:
    """Drop any sentence that looks like an instruction. Returns (clean_text, was_flagged)."""
    if not text:
        return "", False
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    kept = [s for s in sentences if not _INJECTION_RE.search(s)]
    return " ".join(kept).strip(), len(kept) != len(sentences)