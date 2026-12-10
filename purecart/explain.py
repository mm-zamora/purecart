"""Short fallback copy for when Grok isn't available."""


def template_why(name: str, score: int, certified: bool, disqualifiers: list[str], sugar_basis: str) -> str:
    if disqualifiers:
        listed = ", ".join(disqualifiers)
        opening = (
            f"{name} scores {score} out of 100 and is not PureCart Certified "
            f"because the ingredient list includes {listed}."
        )
    elif certified:
        opening = (
            f"{name} scores {score} out of 100 and is PureCart Certified. "
            "The list stays simple, and none of the additives PureCart blocks showed up."
        )
    else:
        opening = (
            f"{name} scores {score} out of 100, short of the 80 needed for PureCart Certified."
        )
    if certified:
        closing = "It is a reasonable pick when you want the cleaner end of this shelf."
    else:
        closing = "A cleaner alternative, when one is listed, beats it on the same rules."
    sugar = sugar_basis.rstrip(".") + "."
    return f"{opening} {sugar} {closing}"
