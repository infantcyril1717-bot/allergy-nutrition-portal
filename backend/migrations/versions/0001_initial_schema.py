"""Initial NutriSafe schema baseline matching existing production tables.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "client_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("diet", sa.String(length=20), nullable=False, server_default="vegetarian"),
        sa.Column("age", sa.Integer(), nullable=True),
        sa.Column("height_cm", sa.Float(), nullable=True),
        sa.Column("weight_kg", sa.Float(), nullable=True),
        sa.Column("primary_goal", sa.String(length=255), nullable=True),
        sa.Column("emergency_contact", sa.String(length=255), nullable=True),
        sa.Column("specialty", sa.String(length=150), nullable=True),
        sa.Column("allergies_declared", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("preferences", sa.JSON(), nullable=False),
        sa.Column("recent_meal_ids", sa.JSON(), nullable=False),
        sa.Column("target_kcal_min", sa.Float(), nullable=True),
        sa.Column("target_kcal_max", sa.Float(), nullable=True),
        sa.Column("target_protein_min", sa.Float(), nullable=True),
        sa.Column("target_protein_max", sa.Float(), nullable=True),
        sa.Column("target_carbs_min", sa.Float(), nullable=True),
        sa.Column("target_carbs_max", sa.Float(), nullable=True),
        sa.Column("target_fat_min", sa.Float(), nullable=True),
        sa.Column("target_fat_max", sa.Float(), nullable=True),
        sa.Column("targets_set_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("targets_source", sa.String(length=40), nullable=True),
        sa.Column("targets_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_client_profiles_id", "client_profiles", ["id"])
    op.create_index("ix_client_profiles_user_id", "client_profiles", ["user_id"], unique=True)

    op.create_table(
        "allergies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("allergen_key", sa.String(length=40), nullable=False),
        sa.Column("raw_name", sa.String(length=100), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("reaction", sa.Text(), nullable=True),
        sa.Column("avoid_notes", sa.Text(), nullable=True),
        sa.Column("diagnosed_year", sa.String(length=10), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("client_id", "allergen_key", name="uq_client_allergen_key"),
    )
    op.create_index("ix_allergies_id", "allergies", ["id"])
    op.create_index("ix_allergies_client_id", "allergies", ["client_id"])
    op.create_index("ix_allergies_allergen_key", "allergies", ["allergen_key"])

    op.create_table(
        "trainer_assignments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("trainer_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("client_id", name="uq_assignment_client"),
    )
    op.create_index("ix_trainer_assignments_id", "trainer_assignments", ["id"])
    op.create_index("ix_trainer_assignments_trainer_id", "trainer_assignments", ["trainer_id"])
    op.create_index("ix_trainer_assignments_client_id", "trainer_assignments", ["client_id"])

    op.create_table(
        "food_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("food_name", sa.String(length=255), nullable=False),
        sa.Column("usda_fdc_id", sa.String(length=32), nullable=True),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("unit", sa.String(length=20), nullable=False),
        sa.Column("grams_equivalent", sa.Float(), nullable=True),
        sa.Column("conversion_note", sa.String(length=255), nullable=True),
        sa.Column("meal_type", sa.String(length=20), nullable=False),
        sa.Column("log_date", sa.Date(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kcal", sa.Float(), nullable=True),
        sa.Column("protein_g", sa.Float(), nullable=True),
        sa.Column("carbs_g", sa.Float(), nullable=True),
        sa.Column("fat_g", sa.Float(), nullable=True),
        sa.Column("nutrition_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("nutrition_source", sa.String(length=50), nullable=False, server_default="unverified"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_food_logs_id", "food_logs", ["id"])
    op.create_index("ix_food_logs_client_id", "food_logs", ["client_id"])
    op.create_index("ix_food_logs_usda_fdc_id", "food_logs", ["usda_fdc_id"])
    op.create_index("ix_food_logs_meal_type", "food_logs", ["meal_type"])
    op.create_index("ix_food_logs_log_date", "food_logs", ["log_date"])

    op.create_table(
        "meal_plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("request_snapshot", sa.JSON(), nullable=False),
        sa.Column("engine_status", sa.String(length=40), nullable=False),
        sa.Column("catalogue_version", sa.String(length=80), nullable=True),
        sa.Column("normalized_allergies", sa.JSON(), nullable=False),
        sa.Column("result_payload", sa.JSON(), nullable=False),
        sa.Column("selected_plan_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("review_status", sa.String(length=30), nullable=False, server_default="Draft"),
        sa.Column("is_stale", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("stale_reason", sa.String(length=255), nullable=True),
        sa.Column("reviewer_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewer_comment", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_meal_plans_id", "meal_plans", ["id"])
    op.create_index("ix_meal_plans_client_id", "meal_plans", ["client_id"])
    op.create_index("ix_meal_plans_engine_status", "meal_plans", ["engine_status"])
    op.create_index("ix_meal_plans_review_status", "meal_plans", ["review_status"])

    op.create_table(
        "nutrition_bound_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("daily_bounds", sa.JSON(), nullable=False),
        sa.Column("updated_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_by_name", sa.String(length=100), nullable=False),
        sa.Column("updated_by_role", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("stale_plans_flagged", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("client_id", "version", name="uq_client_bound_version"),
    )
    op.create_index("ix_nutrition_bound_versions_id", "nutrition_bound_versions", ["id"])
    op.create_index("ix_nutrition_bound_versions_client_id", "nutrition_bound_versions", ["client_id"])

    op.create_table(
        "review_audits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("meal_plan_id", sa.Integer(), sa.ForeignKey("meal_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("actor_role", sa.String(length=20), nullable=False),
        sa.Column("actor_name", sa.String(length=100), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("previous_status", sa.String(length=30), nullable=True),
        sa.Column("new_status", sa.String(length=30), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_review_audits_id", "review_audits", ["id"])
    op.create_index("ix_review_audits_meal_plan_id", "review_audits", ["meal_plan_id"])


def downgrade() -> None:
    op.drop_index("ix_review_audits_meal_plan_id", table_name="review_audits")
    op.drop_index("ix_review_audits_id", table_name="review_audits")
    op.drop_table("review_audits")
    op.drop_index("ix_nutrition_bound_versions_client_id", table_name="nutrition_bound_versions")
    op.drop_index("ix_nutrition_bound_versions_id", table_name="nutrition_bound_versions")
    op.drop_table("nutrition_bound_versions")
    op.drop_index("ix_meal_plans_review_status", table_name="meal_plans")
    op.drop_index("ix_meal_plans_engine_status", table_name="meal_plans")
    op.drop_index("ix_meal_plans_client_id", table_name="meal_plans")
    op.drop_index("ix_meal_plans_id", table_name="meal_plans")
    op.drop_table("meal_plans")
    op.drop_index("ix_food_logs_log_date", table_name="food_logs")
    op.drop_index("ix_food_logs_meal_type", table_name="food_logs")
    op.drop_index("ix_food_logs_usda_fdc_id", table_name="food_logs")
    op.drop_index("ix_food_logs_client_id", table_name="food_logs")
    op.drop_index("ix_food_logs_id", table_name="food_logs")
    op.drop_table("food_logs")
    op.drop_index("ix_trainer_assignments_client_id", table_name="trainer_assignments")
    op.drop_index("ix_trainer_assignments_trainer_id", table_name="trainer_assignments")
    op.drop_index("ix_trainer_assignments_id", table_name="trainer_assignments")
    op.drop_table("trainer_assignments")
    op.drop_index("ix_allergies_allergen_key", table_name="allergies")
    op.drop_index("ix_allergies_client_id", table_name="allergies")
    op.drop_index("ix_allergies_id", table_name="allergies")
    op.drop_table("allergies")
    op.drop_index("ix_client_profiles_user_id", table_name="client_profiles")
    op.drop_index("ix_client_profiles_id", table_name="client_profiles")
    op.drop_table("client_profiles")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_id", table_name="users")
    op.drop_table("users")
