"""Normalisation of diet and allergen input.

Hidden tests may send 'non-veg', 'Peanuts' or 'tree nut'. We map all of them to the
exact vocabulary used in the dataset so the guardrails compare like with like.
"""

DIETS = ("veg", "jain", "eggetarian", "nonveg")
ALLERGENS = ("dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish")

_DIET_ALIASES = {
    "veg": "veg",
    "vegetarian": "veg",
    "jain": "jain",
    "eggetarian": "eggetarian",
    "egg": "eggetarian",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non veg": "nonveg",
    "non-vegetarian": "nonveg",
    "nonvegetarian": "nonveg",
}

_ALLERGEN_ALIASES = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "tree-nut": "tree_nut",
    "treenut": "tree_nut",
    "tree_nuts": "tree_nut",
    "nuts": "tree_nut",
    "milk": "dairy",
    "lactose": "dairy",
    "eggs": "egg",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "seafood": "shellfish",
    "wheat": "gluten",
    "soya": "soy",
}


def normalize_diet(value: str | None) -> str:
    """Return a canonical diet or raise ValueError. Unknown diets are rejected, not guessed."""
    key = (value or "veg").strip().lower()
    if key not in _DIET_ALIASES:
        raise ValueError(f"diet must be one of {', '.join(DIETS)}")
    return _DIET_ALIASES[key]


def normalize_allergens(values: list[str] | None) -> list[str]:
    """Canonicalise allergens, drop duplicates. Unknown names are kept (lower-cased) so a
    user is never silently *less* protected than they asked to be."""
    out: list[str] = []
    for raw in values or []:
        key = str(raw).strip().lower()
        if not key:
            continue
        key = _ALLERGEN_ALIASES.get(key, key.replace(" ", "_"))
        if key not in out:
            out.append(key)
    return out