from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Amount = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Allergen = Literal['milk', 'egg', 'fish', 'shellfish', 'tree_nut', 'peanut', 'wheat', 'soy', 'sesame']
Unit = Literal['g', 'ml', 'count', 'tsp', 'tbsp', 'cup', 'oz', 'lb']


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class PantryItem(StrictModel):
    ingredient_id: str = Field(min_length=1, max_length=120)
    quantity: Amount
    unit: Unit


class Profile(StrictModel):
    budget: Amount = 75
    kcal_min: float = Field(default=1800, ge=500, le=5000)
    kcal_max: float = Field(default=2400, ge=500, le=6000)
    protein_min: float = Field(default=80, ge=0, le=300)
    max_minutes: int | None = Field(default=None, ge=1, le=480)
    allergens: list[Allergen] = Field(default_factory=list)
    excluded_ingredients: list[str] = Field(default_factory=list, max_length=100)
    cuisine_preference: str = Field(default='', max_length=100)
    preferences: str = Field(default='', max_length=1200)
    pantry: list[PantryItem] = Field(default_factory=list, max_length=200)
    prices: dict[str, Amount] = Field(default_factory=dict)

    @model_validator(mode='after')
    def check_consistency(self):
        if self.kcal_min > self.kcal_max:
            raise ValueError('Minimum calories cannot exceed maximum calories')
        ids = [p.ingredient_id for p in self.pantry]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate pantry ingredient; combine quantities first')
        return self


class Meal(StrictModel):
    day: int = Field(ge=1, le=7)
    meal: Literal['breakfast', 'lunch', 'dinner']
    recipe_id: str = Field(min_length=1, max_length=120)
    servings: float = Field(ge=0.25, le=4)


class PlanInput(StrictModel):
    profile: Profile
    meals: list[Meal] = Field(max_length=21)


class AgentInput(StrictModel):
    profile: Profile
    mode: Literal['one_shot', 'verify_only', 'agent'] = 'agent'


class ModelPlan(StrictModel):
    meals: list[Meal] = Field(min_length=21, max_length=21)


class InterpretationInput(StrictModel):
    text: str = Field(min_length=1, max_length=1200)


class ExtractedPreferences(StrictModel):
    budget: Amount | None
    protein_min: float | None = Field(ge=0, le=300)
    max_minutes: int | None = Field(ge=1, le=480)
    allergens: list[Allergen]
    cuisine_preference: str = Field(max_length=100)
    preferences: str = Field(max_length=1200)


class Approval(StrictModel):
    confirm: Literal[True]
