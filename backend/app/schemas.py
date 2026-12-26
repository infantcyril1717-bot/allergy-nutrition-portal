from datetime import date, datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


# --- Existing Auth Schemas (Preserved) ---

class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class UserLogin(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: Literal["client", "trainer"]
    is_active: bool


class TokenResponse(BaseModel):
    access_token: Optional[str] = None
    token_type: str = "bearer"
    csrf_token: Optional[str] = None
    user: UserResponse


class SessionResponse(BaseModel):
    user: UserResponse
    csrf_token: Optional[str] = None


# --- Profile & Targets Schemas ---

class NutritionBound(BaseModel):
    min: Optional[float] = Field(default=None, ge=0, le=1_000_000)
    max: Optional[float] = Field(default=None, ge=0, le=1_000_000)

    @model_validator(mode="after")
    def check_order(self):
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("min cannot exceed max")
        if self.min is not None:
            self.min = round(self.min, 3)
        if self.max is not None:
            self.max = round(self.max, 3)
        return self


class NutritionTargetsUpdate(BaseModel):
    kcal: Optional[NutritionBound] = None
    protein_g: Optional[NutritionBound] = None
    carbs_g: Optional[NutritionBound] = None
    fat_g: Optional[NutritionBound] = None
    clear_nutrients: Optional[list[Literal["kcal", "protein_g", "carbs_g", "fat_g"]]] = None
    note: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def check_at_least_one(self):
        def _has_bound(b: Optional[NutritionBound]) -> bool:
            return b is not None and (b.min is not None or b.max is not None)

        has_clear = bool(self.clear_nutrients)
        if not has_clear and not any(
            _has_bound(getattr(self, k)) for k in ("kcal", "protein_g", "carbs_g", "fat_g")
        ):
            raise ValueError("Provide at least one nutrition target bound (min or max) or clear_nutrients.")
        return self


class NutritionBoundVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: int
    version: int
    daily_bounds: dict[str, dict[str, float]]
    updated_by_id: Optional[int] = None
    updated_by_name: str
    updated_by_role: str
    note: Optional[str] = None
    stale_plans_flagged: int
    created_at: datetime


class ProfileUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    diet: Optional[Literal["vegan", "vegetarian", "omnivore"]] = None
    age: Optional[int] = Field(default=None, ge=18, le=120)
    height_cm: Optional[float] = Field(default=None, gt=50, le=260)
    weight_kg: Optional[float] = Field(default=None, gt=20, le=350)
    primary_goal: Optional[str] = Field(default=None, max_length=255)
    emergency_contact: Optional[str] = Field(default=None, max_length=255)
    specialty: Optional[str] = Field(default=None, max_length=150)
    preferences: Optional[list[str]] = Field(default=None, max_length=100)
    recent_meal_ids: Optional[list[str]] = Field(default=None, max_length=100)


class AssignedTrainerInfo(BaseModel):
    id: int
    name: str
    email: str
    specialty: Optional[str] = None
    assigned_at: datetime


class ProfileResponse(BaseModel):
    id: int
    name: str
    email: str
    role: Literal["client", "trainer"]
    is_active: bool
    diet: str
    age: Optional[int] = None
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    primary_goal: Optional[str] = None
    emergency_contact: Optional[str] = None
    specialty: Optional[str] = None
    allergies_declared: bool
    allergies_count: int
    preferences: list[str]
    recent_meal_ids: list[str]
    daily_bounds: dict[str, dict[str, float]]
    targets_version: Optional[int] = None
    targets_source: Optional[str] = None
    targets_updated_at: Optional[datetime] = None
    assigned_trainer: Optional[AssignedTrainerInfo] = None


# --- Allergy Schemas ---

class AllergyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    severity: Literal["Mild", "Moderate", "Severe"] = "Severe"
    reaction: Optional[str] = Field(default=None, max_length=500)
    avoid_notes: Optional[str] = Field(default=None, max_length=500)
    diagnosed_year: Optional[str] = Field(default=None, max_length=10)


class AllergyUpdate(BaseModel):
    severity: Optional[Literal["Mild", "Moderate", "Severe"]] = None
    reaction: Optional[str] = Field(default=None, max_length=500)
    avoid_notes: Optional[str] = Field(default=None, max_length=500)
    diagnosed_year: Optional[str] = Field(default=None, max_length=10)


class AllergyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: int
    allergen_key: str
    raw_name: str
    severity: str
    reaction: Optional[str] = None
    avoid_notes: Optional[str] = None
    diagnosed_year: Optional[str] = None
    created_at: datetime
    updated_at: datetime


# --- Food Tracking Schemas ---

class FoodLogCreate(BaseModel):
    food_name: str = Field(min_length=1, max_length=255)
    usda_fdc_id: Optional[str] = Field(default=None, max_length=32)
    quantity: float = Field(gt=0, le=50_000)
    unit: Literal["g", "kg", "oz", "lb", "ml", "tsp", "tbsp", "cup", "serving"] = "g"
    grams_per_serving: Optional[float] = Field(default=None, gt=0, le=5000)
    meal_type: Literal["breakfast", "lunch", "dinner", "snacks"]
    log_date: date
    consumed_at: Optional[datetime] = None
    notes: Optional[str] = Field(default=None, max_length=500)
    # Optional manual nutrition values from a verified food label when NOT using USDA
    manual_kcal: Optional[float] = Field(default=None, ge=0, le=10_000)
    manual_protein_g: Optional[float] = Field(default=None, ge=0, le=1000)
    manual_carbs_g: Optional[float] = Field(default=None, ge=0, le=1000)
    manual_fat_g: Optional[float] = Field(default=None, ge=0, le=1000)


class FoodLogUpdate(BaseModel):
    food_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    usda_fdc_id: Optional[str] = Field(default=None, max_length=32)
    quantity: Optional[float] = Field(default=None, gt=0, le=50_000)
    unit: Optional[Literal["g", "kg", "oz", "lb", "ml", "tsp", "tbsp", "cup", "serving"]] = None
    grams_per_serving: Optional[float] = Field(default=None, gt=0, le=5000)
    meal_type: Optional[Literal["breakfast", "lunch", "dinner", "snacks"]] = None
    log_date: Optional[date] = None
    consumed_at: Optional[datetime] = None
    notes: Optional[str] = Field(default=None, max_length=500)
    manual_kcal: Optional[float] = Field(default=None, ge=0, le=10_000)
    manual_protein_g: Optional[float] = Field(default=None, ge=0, le=1000)
    manual_carbs_g: Optional[float] = Field(default=None, ge=0, le=1000)
    manual_fat_g: Optional[float] = Field(default=None, ge=0, le=1000)


class FoodLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: int
    food_name: str
    usda_fdc_id: Optional[str] = None
    quantity: float
    unit: str
    grams_equivalent: Optional[float] = None
    conversion_note: Optional[str] = None
    meal_type: str
    log_date: date
    consumed_at: datetime
    kcal: Optional[float] = None
    protein_g: Optional[float] = None
    carbs_g: Optional[float] = None
    fat_g: Optional[float] = None
    nutrition_verified: bool
    nutrition_source: str
    nutrition_verification_status: str = "unverified"
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime


# --- AI/ML Recommendation & Review Schemas ---

class GenerateRecommendationRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=160)
    top_k: int = Field(default=3, ge=1, le=10)
    # Optional override only for bounds ONLY when client has no saved targets yet?
    # No — server reads trusted targets from DB; user updates targets via PUT /profile/targets first.


class ReplaceMealRequest(BaseModel):
    slot: Literal["breakfast", "lunch", "dinner"]
    feedback: Literal["disliked", "skipped", "repeat"]
    plan_index: int = Field(default=0, ge=0, le=9)


class RecheckDayRequest(BaseModel):
    breakfast: str = Field(min_length=1, max_length=64)
    lunch: str = Field(min_length=1, max_length=64)
    dinner: str = Field(min_length=1, max_length=64)


class SelectPlanOptionRequest(BaseModel):
    selected_plan_index: int = Field(ge=0, le=9)
    expected_version: Optional[int] = Field(default=None, ge=1)


class MealPlanResponse(BaseModel):
    id: int
    client_id: int
    client_name: Optional[str] = None
    title: str
    engine_status: str
    catalogue_version: Optional[str] = None
    normalized_allergies: list[str]
    request_snapshot: dict[str, Any]
    result_payload: dict[str, Any]
    selected_plan_index: int
    review_status: str
    is_stale: bool
    stale_reason: Optional[str] = None
    invalidated_at: Optional[datetime] = None
    version: int = 1
    reviewer_id: Optional[int] = None
    reviewer_name: Optional[str] = None
    reviewer_comment: Optional[str] = None
    submitted_at: Optional[datetime] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class ReviewAuditResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    meal_plan_id: int
    actor_id: Optional[int] = None
    actor_role: str
    actor_name: str
    action: str
    previous_status: Optional[str] = None
    new_status: Optional[str] = None
    comment: Optional[str] = None
    details: Optional[dict[str, Any]] = None
    created_at: datetime


class AssignClientRequest(BaseModel):
    client_email: str = Field(min_length=5, max_length=255)
    notes: Optional[str] = Field(default=None, max_length=500)


class TrainerReviewActionRequest(BaseModel):
    action: Literal["approve", "reject", "request_revision"]
    comment: str = Field(min_length=2, max_length=1000)
    expected_version: Optional[int] = Field(default=None, ge=1)


class PortalAuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_user_id: Optional[int] = None
    actor_id: Optional[int] = None
    actor_role: str
    actor_name: str
    action: str
    entity_type: str
    entity_id: Optional[int] = None
    summary: Optional[str] = None
    details: Optional[dict[str, Any]] = None
    created_at: datetime


class DeleteAccountRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    confirmation: Literal["DELETE MY ACCOUNT"]
    purge_personal_data: bool = False
