"""Pydantic-моделі запитів і відповідей."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CategoryCreate(BaseModel):
    """Модель створення категорії."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=2, max_length=40)


class CategoryRead(CategoryCreate):
    """Модель відповіді з категорією."""

    id: int


class RecordCreate(BaseModel):
    """Модель створення запису (час відновлення в хвилинах)."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    code: str = Field(min_length=3, max_length=40)
    title: str = Field(min_length=3, max_length=120)
    category_id: int = Field(gt=0)
    value: float = Field(ge=0, allow_inf_nan=False)
    status: Literal["new", "in_progress", "done"]


class RecordReplace(RecordCreate):
    """Модель повної заміни запису: усі поля обов’язкові."""


class RecordRead(RecordCreate):
    """Модель відповіді із записом."""

    id: int
    category_name: str


class StudentRead(BaseModel):
    """Модель відповіді з даними студента."""

    student_name: str
    group_name: str
    variant_number: int
