from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator

from .calendar import parse_date, zone_name

Amount = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Allergen = Literal['milk', 'egg', 'fish', 'shellfish', 'tree_nut', 'peanut', 'wheat', 'soy', 'sesame']
Unit = Literal['g', 'ml', 'count', 'tsp', 'tbsp', 'cup', 'oz', 'lb']


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class PantryItem(StrictModel):
    ingredient_id: str = Field(min_length=1, max_length=120)
    quantity: Amount
    unit: Unit


OtherUnit = Literal['count', 'g', 'oz', 'cup', 'ml', 'pack', 'bottle', 'box']


class NutritionPerUnit(StrictModel):
    kcal: Amount
    protein_g: Amount
    carbs_g: Amount
    fat_g: Amount


class PantryOther(StrictModel):
    # Food that isn't in the verified catalog (stage 3): stored and shown, never planned or bought.
    id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=80)
    quantity: Amount
    unit: OtherUnit
    nutrition_per_unit: NutritionPerUnit | None = None
    source: str | None = Field(default=None, max_length=40)
    label_note: str | None = Field(default=None, max_length=240)

    @field_validator('name')
    @classmethod
    def strip_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError('Name cannot be blank')
        return value


class PantryOtherWrite(PantryOther):
    id: str | None = Field(default=None, min_length=1, max_length=40)  # the server assigns one when missing


class DayTargets(StrictModel):
    kcal_min: float = Field(ge=500, le=5000)
    kcal_max: float = Field(ge=500, le=6000)
    protein_min: float = Field(ge=0, le=300)

    @model_validator(mode='after')
    def ordered(self):
        if self.kcal_min > self.kcal_max:
            raise ValueError('Minimum calories cannot exceed maximum calories')
        return self


ProteinTag = Literal['chicken', 'beef', 'fish', 'eggs', 'shrimp', 'pork', 'tofu_beans']
DietStyle = Literal['none', 'vegetarian', 'vegan', 'pescatarian', 'no_pork', 'halal']
HealthFlag = Literal['pregnant_or_breastfeeding', 'chronic_condition', 'diet_treatment']
TasteItem = Annotated[str, Field(min_length=1, max_length=60)]

DayType = Literal['training', 'rest']
DayOverrides = dict[Literal['1', '2', '3', '4', '5', '6', '7'], DayType]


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
    pantry_other: list[PantryOther] = Field(default_factory=list, max_length=100)
    prices: dict[str, Amount] = Field(default_factory=dict)
    training_days: list[Annotated[int, Field(ge=1, le=7, strict=True)]] = Field(default_factory=list, max_length=7)
    training_targets: DayTargets | None = None
    rest_targets: DayTargets | None = None
    # v1 profile layer. All optional with defaults, so profiles saved before v1 still load.
    name: str = Field(default='', max_length=40)
    height_cm: float | None = Field(default=None, ge=120, le=230)
    weight_kg: float | None = Field(default=None, ge=30, le=250)
    age: int | None = Field(default=None, ge=13, le=100)
    sex: Literal['female', 'male'] | None = None
    goal: Literal['lose_fat', 'build_muscle', 'maintain', 'tone_up'] = 'maintain'
    pace: Literal['gentle', 'standard'] = 'standard'
    training_intensity: Literal['light', 'moderate', 'hard'] = 'moderate'
    units: Literal['us', 'metric'] = 'us'
    liked_proteins: list[ProteinTag] = Field(default_factory=list, max_length=7)
    diet_style: DietStyle = 'none'
    liked_foods: list[TasteItem] = Field(default_factory=list, max_length=30)
    dislikes: list[TasteItem] = Field(default_factory=list, max_length=30)
    health_flags: list[HealthFlag] = Field(default_factory=list, max_length=3)
    targets_mode: Literal['auto', 'manual'] = 'manual'
    onboarded_at: str | None = Field(default=None, max_length=40)

    def day_type(self, day, overrides=None):
        return (overrides or {}).get(str(day), 'training' if day in self.training_days else 'rest')

    def targets_for(self, day, overrides=None):
        target = self.training_targets if self.day_type(day, overrides) == 'training' else self.rest_targets
        return target or DayTargets(kcal_min=self.kcal_min, kcal_max=self.kcal_max, protein_min=self.protein_min)

    def for_day(self, day, overrides=None):
        return self.model_copy(update=self.targets_for(day, overrides).model_dump())

    @model_validator(mode='after')
    def check_consistency(self):
        if self.kcal_min > self.kcal_max:
            raise ValueError('Minimum calories cannot exceed maximum calories')
        if len(self.training_days) != len(set(self.training_days)):
            raise ValueError('Duplicate training day')
        for field in ('liked_proteins', 'health_flags'):
            if len(getattr(self, field)) != len(set(getattr(self, field))):
                raise ValueError(f'Duplicate value in {field}')
        ids = [p.ingredient_id for p in self.pantry]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate pantry ingredient; combine quantities first')
        other_ids = [o.id for o in self.pantry_other]
        if len(other_ids) != len(set(other_ids)):
            raise ValueError('Duplicate other-food id')
        return self


class Meal(StrictModel):
    day: int = Field(ge=1, le=7)
    meal: Literal['breakfast', 'lunch', 'dinner']
    recipe_id: str = Field(min_length=1, max_length=120)
    servings: float = Field(ge=0.25, le=4)


class CalendarInput(StrictModel):
    week_start: str | None = None
    timezone: str | None = Field(default=None, max_length=100)

    @field_validator('week_start')
    @classmethod
    def monday_only(cls, value):
        if value is not None and parse_date(value).weekday() != 0:
            raise ValueError('week_start must be a Monday.')
        return value

    @field_validator('timezone')
    @classmethod
    def valid_zone(cls, value):
        return zone_name(value) if value is not None else None


class PlanInput(CalendarInput):
    profile: Profile
    meals: list[Meal] = Field(max_length=21)
    day_types: DayOverrides = Field(default_factory=dict)


class AgentInput(CalendarInput):
    # A runnable Swagger example; omit week_start so it never becomes a stale date.
    model_config = ConfigDict(json_schema_extra={'examples': [{
        'profile': {'budget': 75, 'kcal_min': 2300, 'kcal_max': 2900,
                    'protein_min': 110, 'max_minutes': 30},
        'mode': 'agent',
        'timezone': 'America/New_York',
    }]})

    profile: Profile
    mode: Literal['one_shot', 'verify_only', 'agent'] = 'agent'


class ProfileWrite(StrictModel):
    version: int = Field(ge=0, strict=True)
    profile: Profile


class FoodMatchInput(StrictModel):
    texts: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(max_length=30)


class TargetsPreviewInput(StrictModel):
    profile: Profile


class PantryWrite(StrictModel):
    version: int = Field(ge=0, strict=True)
    items: list[PantryItem] = Field(max_length=200)
    # Omitted = unchanged, so an older client that only sends `items` never wipes other food.
    pantry_other: list[PantryOtherWrite] | None = Field(default=None, max_length=100)


class NutritionLookupInput(StrictModel):
    query: str = Field(min_length=1, max_length=120)
    amount: float | None = Field(default=None, gt=0, le=100000)
    unit: str | None = Field(default=None, max_length=12)


class SuggestInput(StrictModel):
    names: list[Annotated[str, Field(min_length=1, max_length=120)]] = Field(min_length=1, max_length=30)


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
    save_dish: bool = False   # custom_meal only: also keep the dish in My dishes


# Share of the planned meal actually eaten. Above 1 records eating more than planned: the log is the
# real record, so it may push the day over target (shown, never blocked). Planning ranges are unchanged.
LOG_PORTIONS = (0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3)


class MealLogInput(StrictModel):
    date: str
    meal: Literal['breakfast', 'lunch', 'dinner']
    portion: float
    plan_version: int = Field(ge=1, strict=True)
    timezone: str | None = Field(default=None, max_length=100)

    @field_validator('portion', mode='before')
    @classmethod
    def portion_choice(cls, value):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value not in LOG_PORTIONS:
            raise ValueError('portion must be 0.25, 0.5, 0.75 or 1 of the planned meal, or 1.25, 1.5, 2 or 3 when you ate more.')
        return value

    @field_validator('date')
    @classmethod
    def valid_date(cls, value):
        parse_date(value)
        return value

    @field_validator('timezone')
    @classmethod
    def valid_zone(cls, value):
        return zone_name(value) if value is not None else None


class CheckinInput(StrictModel):
    date: str
    result: Literal['as_planned', 'rest', 'extra']
    plan_version: int = Field(ge=1, strict=True)
    timezone: str | None = Field(default=None, max_length=100)
    intensity: Literal['light', 'moderate', 'hard'] | None = None
    soreness: Annotated[int, Field(ge=1, le=3, strict=True)] | None = None
    energy: Annotated[int, Field(ge=1, le=3, strict=True)] | None = None

    @field_validator('date')
    @classmethod
    def valid_date(cls, value):
        parse_date(value)
        return value

    @field_validator('timezone')
    @classmethod
    def valid_zone(cls, value):
        return zone_name(value) if value is not None else None


class ReplaceMealInput(CalendarInput):
    date: str
    meal: Literal['breakfast', 'lunch', 'dinner']
    plan_version: int = Field(ge=1, strict=True)
    recipe_id: str | None = Field(default=None, min_length=1, max_length=120)
    accept_off_target: bool = False   # "Save anyway": the user chose a dish over or under this day's target

    @field_validator('date')
    @classmethod
    def valid_date(cls, value):
        parse_date(value)
        return value


class ReplaceOptionsInput(ReplaceMealInput):
    """Same request as replace-meal, without choosing a recipe; optional search and filter."""
    recipe_id: None = None
    accept_off_target: Literal[False] = False
    query: str | None = Field(default=None, max_length=80)
    filter: Literal['mine', 'quick', 'on_shelf'] | None = None
    requested_recipe_id: str | None = Field(default=None, min_length=1, max_length=120)


class ChatInput(StrictModel):
    text: str = Field(min_length=1, max_length=1200)
    conversation_id: str | None = Field(default=None, min_length=1, max_length=64)
    version: int = Field(ge=0, strict=True)
    date: str | None = None
    timezone: str | None = Field(default=None, max_length=100)

    @field_validator('date')
    @classmethod
    def valid_date(cls, value):
        if value is not None:
            parse_date(value)
        return value

    @field_validator('timezone')
    @classmethod
    def valid_zone(cls, value):
        return zone_name(value) if value is not None else None


class ChatActionInput(StrictModel):
    action: Literal['summary_today', 'replace_dinner_today', 'replace_lunch_tomorrow']
    conversation_id: str | None = Field(default=None, min_length=1, max_length=64)
    version: int = Field(ge=0, strict=True)
    timezone: str | None = Field(default=None, max_length=100)

    @field_validator('timezone')
    @classmethod
    def valid_zone(cls, value):
        return zone_name(value) if value is not None else None


class ChatIntent(StrictModel):
    action: Literal['summary', 'replace', 'clarify', 'custom_dish', 'log_extra']
    date: str | None
    meal: Literal['breakfast', 'lunch', 'dinner'] | None
    recipe_id: str | None = Field(max_length=120)
    # custom_dish (5c): a dish the user wants to eat that isn't a plain catalog swap.
    dish_name: str | None = Field(default=None, max_length=80)
    details: str | None = Field(default=None, max_length=300)
    # log_extra (stage 6): food eaten (or about to be eaten) that isn't a planned meal.
    food_name: str | None = Field(default=None, max_length=80)
    amount: str | None = Field(default=None, max_length=40)
    wants_adjust: bool | None = None

    @field_validator('date')
    @classmethod
    def valid_date(cls, value):
        if value is not None:
            parse_date(value)
        return value


# ---------- My dishes (v1 stage 5) ----------
MealSlot = Literal['breakfast', 'lunch', 'dinner']
LineSource = Literal['catalog', 'usda', 'estimate', 'manual', 'none']


class NutritionValues(StrictModel):
    kcal: float = Field(ge=0, le=20000)
    protein_g: float = Field(ge=0, le=2000)
    carbs_g: float = Field(ge=0, le=4000)
    fat_g: float = Field(ge=0, le=2000)


class EstimatePer100(StrictModel):
    """Avo's earlier per-100 g guess for a line, sent back so a weight change doesn't ask the model again."""
    kcal_low: float = Field(ge=0, le=900)
    kcal_high: float = Field(ge=0, le=900)
    protein_g: float = Field(ge=0, le=100)
    carbs_g: float = Field(ge=0, le=100)
    fat_g: float = Field(ge=0, le=100)
    typical_grams: float = Field(gt=0, le=5000)


class DishLineIn(StrictModel):
    """A line as typed: either a whole phrase in `name`, or name + quantity + unit."""
    name: str = Field(min_length=1, max_length=120)
    quantity: float | None = Field(default=None, gt=0, le=100000)
    unit: str | None = Field(default=None, max_length=20)
    ingredient_id: str | None = Field(default=None, max_length=120)   # the user's pick; None = match automatically
    no_match: bool = False                                              # the user said "not in the catalog"
    grams: float | None = Field(default=None, gt=0, le=100000)
    manual: NutritionValues | None = None
    prior_estimate: EstimatePer100 | None = None


class DishPreviewInput(StrictModel):
    servings: float = Field(default=1, gt=0, le=50)
    lines: list[DishLineIn] = Field(min_length=1, max_length=40)


class DishLine(StrictModel):
    """A line as the preview resolved it; the server re-derives sources, allergens and sums on save."""
    name: str = Field(min_length=1, max_length=120)
    quantity: float | None = Field(default=None, gt=0, le=100000)
    unit: str | None = Field(default=None, max_length=20)
    ingredient_id: str | None = Field(default=None, max_length=120)
    grams: float | None = Field(default=None, gt=0, le=100000)
    grams_basis: str | None = Field(default=None, max_length=160)
    source: LineSource
    ref: str | None = Field(default=None, max_length=240)
    per_100g: NutritionValues | None = None
    nutrition: NutritionValues | None = None
    kcal_low: float | None = Field(default=None, ge=0, le=20000)
    kcal_high: float | None = Field(default=None, ge=0, le=20000)
    estimate_100g: EstimatePer100 | None = None
    allergens: list[Allergen] = Field(default_factory=list)


class DishSave(StrictModel):
    name: str = Field(min_length=1, max_length=80)
    servings: float = Field(gt=0, le=50)
    meal_types: list[MealSlot] = Field(min_length=1, max_length=3)
    minutes: int | None = Field(default=None, ge=1, le=480)
    steps: str = Field(default='', max_length=2000)
    emoji: str | None = Field(default=None, max_length=8)
    lines: list[DishLine] = Field(min_length=1, max_length=40)
    confirmed_allergens: list[Allergen] = Field(default_factory=list)  # "possible" allergens the user kept
    prioritized: bool = True
    draft_id: str | None = Field(default=None, max_length=40)            # the background estimate this came from


class DishDraftInput(StrictModel):
    """The form as typed. Avo estimates it in the background; nothing is planned until it's checked and saved."""
    name: str = Field(min_length=1, max_length=80)
    servings: float = Field(gt=0, le=50)
    meal_types: list[MealSlot] = Field(min_length=1, max_length=3)
    minutes: int | None = Field(default=None, ge=1, le=480)
    steps: str = Field(default='', max_length=2000)
    emoji: str | None = Field(default=None, max_length=8)
    prioritized: bool = True
    lines: list[DishLineIn] = Field(min_length=1, max_length=40)
    edit_of: str | None = Field(default=None, max_length=40)              # a saved dish being changed
    replaces: str | None = Field(default=None, max_length=40)             # an older draft this one supersedes


# ---------- Custom dish via chat (v1 stage 5c) ----------
class CustomDishInput(StrictModel):
    """Ask Avo to draft and estimate a dish named in chat; runs in the background as a hidden draft."""
    dish_name: str = Field(min_length=1, max_length=80)
    details: str | None = Field(default=None, max_length=300)
    date: str
    meal: MealSlot
    timezone: str | None = Field(default=None, max_length=100)

    @field_validator('date')
    @classmethod
    def valid_date(cls, value):
        parse_date(value)
        return value


class CustomMealInput(StrictModel):
    """Put a ready chat draft into one meal of the saved plan, as a proposal the user confirms."""
    draft_id: str = Field(min_length=1, max_length=40)
    date: str
    meal: MealSlot
    plan_version: int = Field(ge=1, strict=True)
    timezone: str | None = Field(default=None, max_length=100)
    week_start: str | None = None
    accept_off_target: bool = False

    @field_validator('date')
    @classmethod
    def valid_date(cls, value):
        parse_date(value)
        return value


# ---------- Off-plan food (v1 stage 6) ----------
class ExtraPreviewInput(StrictModel):
    """Free text ("2 slices of pizza") or fields; typed numbers (kcal...) are used as given. Writes nothing."""
    text: str | None = Field(default=None, max_length=200)
    name: str | None = Field(default=None, max_length=80)
    amount: float | None = Field(default=None, gt=0, le=10000)
    unit: str | None = Field(default=None, max_length=20)
    kcal: float | None = Field(default=None, gt=0, le=10000)
    protein_g: float | None = Field(default=None, ge=0, le=1000)
    carbs_g: float | None = Field(default=None, ge=0, le=2000)
    fat_g: float | None = Field(default=None, ge=0, le=1000)
    date: str
    timezone: str | None = Field(default=None, max_length=100)

    @field_validator('date')
    @classmethod
    def valid_date(cls, value):
        parse_date(value)
        return value


class ExtraSave(StrictModel):
    date: str
    timezone: str | None = Field(default=None, max_length=100)
    plan_version: int | None = Field(default=None, ge=1)
    name: str = Field(min_length=1, max_length=80)
    amount: float = Field(gt=0, le=10000)
    unit: str = Field(min_length=1, max_length=20)
    nutrition: NutritionValues
    kcal_low: float | None = Field(default=None, ge=0, le=20000)
    kcal_high: float | None = Field(default=None, ge=0, le=20000)
    source: Literal['database', 'label', 'estimate', 'user_recipe']
    source_ref: str | None = Field(default=None, max_length=240)
    take_other_id: str | None = Field(default=None, max_length=40)
    take_amount: float | None = Field(default=None, gt=0, le=10000)
    wants_adjust: bool = True

    @field_validator('date')
    @classmethod
    def valid_date(cls, value):
        parse_date(value)
        return value


class ClientEvent(StrictModel):
    """Usage events only the page can see (handoff section 5). Counts and labels, no free text."""
    name: Literal['onboarding_step', 'onboarding_done', 'scan_saved', 'adjustment_dismissed']
    run: str | None = Field(default=None, pattern=r'^[A-Za-z0-9_-]{1,40}$')
    step: int | None = Field(default=None, ge=0, le=6)
    mode: Literal['auto', 'manual'] | None = None
    kind: Literal['extra_adjust', 'day_adjust'] | None = None
    matched: int | None = Field(default=None, ge=0, le=200)
    other: int | None = Field(default=None, ge=0, le=200)
    ignored: int | None = Field(default=None, ge=0, le=200)
    undecided: int | None = Field(default=None, ge=0, le=200)


class ModeInput(StrictModel):
    mode: Literal['demo', 'personal']
    timezone: str | None = Field(default=None, max_length=64)
