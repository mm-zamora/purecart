"""Shapes we ask Grok for, and the cards the pages actually render."""

from pydantic import BaseModel, ConfigDict, Field


class _Loose(BaseModel):
    model_config = ConfigDict(extra="ignore")


class MacroView(_Loose):
    serving: str = ""
    calories: float | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = None
    sugar_g: float | None = None
    sodium_mg: float | None = None
    source: str = "unavailable"  # open_food_facts, published, web, estimate, unavailable
    source_label: str = ""
    source_url: str = ""


class Card(_Loose):
    id: str
    name: str
    brand: str = ""
    ingredients: str = ""
    ingredients_html: str = ""
    group: str = ""
    category: str = ""
    quantity: str = ""
    reason: str = ""
    why: str = ""
    score: int = 0
    color: str = "yellow"
    certified: bool = False
    disqualifiers: list[str] = Field(default_factory=list)
    macros: MacroView = Field(default_factory=MacroView)
    sugar_line: str = ""
    macro_line: str = ""
    confidence: str = "medium"
    source_label: str = ""
    tip: str = ""
    tip_score: int | None = None
    tip_color: str = ""
    tip_macros: MacroView | None = None
    tip_delta: str = ""
    data_source: str = "open_food_facts"


class Combo(_Loose):
    name: str
    item_ids: list[str] = Field(default_factory=list)
    note: str = ""


class ServingUse(_Loose):
    id: str
    servings: float = 1


class DayPlan(_Loose):
    day: int
    title: str
    breakfast: list[ServingUse] = Field(default_factory=list)
    lunch: list[ServingUse] = Field(default_factory=list)
    dinner: list[ServingUse] = Field(default_factory=list)
    snacks: list[ServingUse] = Field(default_factory=list)
    note: str = ""


class GroceryList(_Loose):
    intro: str = ""
    items: list[Card] = Field(default_factory=list)
    combos: list[Combo] = Field(default_factory=list)
    days: int = 14
    store: str | None = None
    question: str = ""


class MealPlan(_Loose):
    days: list[DayPlan] = Field(default_factory=list)


class Recipe(_Loose):
    name: str
    ingredients: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    note: str = ""


class Recipes(_Loose):
    recipes: list[Recipe] = Field(default_factory=list)


class CheckResult(_Loose):
    kind: str = "card"  # card, clarify, missing
    message: str = ""
    card: Card | None = None
    alternatives: list[Card] = Field(default_factory=list)
    choices: list[Card] = Field(default_factory=list)


class FastFoodResult(_Loose):
    restaurant: str = ""
    note: str = ""
    orders: list[Card] = Field(default_factory=list)


# What the model is allowed to send. Scores are not fields on these.


class ModelMacros(_Loose):
    serving: str = ""
    calories: float | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = None
    sugar_g: float | None = None
    sodium_mg: float | None = None


class ModelCartItem(_Loose):
    code: str
    quantity: str = "1"
    reason: str = ""
    why: str = ""
    serving: str = ""
    calories: float | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = None
    sugar_g: float | None = None
    sodium_mg: float | None = None


class ModelCombo(_Loose):
    name: str = "Meal"
    codes: list[str] = Field(default_factory=list)
    note: str = ""


class ModelCart(_Loose):
    intro: str = ""
    items: list[ModelCartItem] = Field(default_factory=list)
    combos: list[ModelCombo] = Field(default_factory=list)


class ModelUse(_Loose):
    code: str
    servings: float = 1


class ModelDay(_Loose):
    day: int = 1
    title: str = ""
    breakfast: list[ModelUse] = Field(default_factory=list)
    lunch: list[ModelUse] = Field(default_factory=list)
    dinner: list[ModelUse] = Field(default_factory=list)
    snacks: list[ModelUse] = Field(default_factory=list)
    note: str = ""


class ModelPlan(_Loose):
    days: list[ModelDay] = Field(default_factory=list)


class ModelRecipe(_Loose):
    name: str = ""
    ingredients: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    note: str = ""


class ModelRecipes(_Loose):
    recipes: list[ModelRecipe] = Field(default_factory=list)


class ModelExplain(_Loose):
    why: str = ""
    serving: str = ""
    calories: float | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = None
    sugar_g: float | None = None
    sodium_mg: float | None = None


class ModelAlternative(_Loose):
    code: str = ""
    name: str = ""
    brand: str = ""
    ingredients: str = ""
    why: str = ""


class ModelCheck(_Loose):
    name: str = ""
    brand: str = ""
    ingredients: str = ""
    why: str = ""
    serving: str = ""
    item_type: str = "meal"
    calories: float | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = None
    sugar_g: float | None = None
    sodium_mg: float | None = None
    confidence: str = "medium"
    alternatives: list[ModelAlternative] = Field(default_factory=list)


class ModelOrder(_Loose):
    name: str
    ingredients: str = ""
    why: str = ""
    serving: str = ""
    item_type: str = "meal"
    calories: float | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = None
    sugar_g: float | None = None
    sodium_mg: float | None = None
    tip: str = ""
    tip_ingredients: str = ""
    tip_serving: str = ""
    tip_calories: float | None = None
    tip_protein_g: float | None = None
    tip_carbs_g: float | None = None
    tip_fat_g: float | None = None
    tip_fiber_g: float | None = None
    tip_sugar_g: float | None = None
    tip_sodium_mg: float | None = None
    confidence: str = "medium"


class ModelFastFood(_Loose):
    restaurant: str = ""
    note: str = ""
    orders: list[ModelOrder] = Field(default_factory=list)
