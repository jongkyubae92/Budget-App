"""입력값 검증 함수 모음.

모든 함수는 '문자열 하나를 받아 올바른 값으로 바꿔 돌려주거나,
ValidationError(원인 + 힌트) 를 던지는' 같은 계약을 가진다.
그래서 대화형 입력, 옵션 인자, CSV import 에서 똑같이 재사용할 수 있다.
"""

from __future__ import annotations

import re
from datetime import datetime

from budget_app.errors import ValidationError
from budget_app.models import TRANSACTION_TYPES

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
_CATEGORY_RE = re.compile(r"^[^\s,]{1,30}$")
MAX_AMOUNT = 1_000_000_000_000  # 1조 원


def parse_date(value: str) -> str:
    value = value.strip()
    if not _DATE_RE.match(value):
        raise ValidationError("날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).", "예: 2024-01-15")
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ValidationError(
            f"존재하지 않는 날짜입니다: {value}", "월은 01~12, 일은 그 달의 마지막 날까지 입력하세요. 예: 2024-01-15"
        ) from None
    return value


def parse_month(value: str) -> str:
    value = value.strip()
    if not _MONTH_RE.match(value) or not 1 <= int(value[5:7]) <= 12:
        raise ValidationError("월 형식이 올바르지 않습니다 (YYYY-MM).", "예: 2024-01")
    return value


def parse_type(value: str) -> str:
    value = value.strip().lower()
    if value not in TRANSACTION_TYPES:
        raise ValidationError(
            f"허용되지 않은 타입입니다: '{value}'", "income(수입) 또는 expense(지출) 중 하나를 입력하세요."
        )
    return value


def parse_amount(value: str) -> int:
    raw = value.strip().replace(",", "").replace("_", "")
    if raw.endswith("원"):
        raw = raw[:-1]
    try:
        amount = int(raw)
    except ValueError:
        raise ValidationError(
            f"금액은 정수여야 합니다: '{value.strip()}'", "숫자만 입력하세요. 예: 15000 (소수점 불가)"
        ) from None
    if amount <= 0:
        raise ValidationError("금액은 0보다 큰 양수여야 합니다.", "예: 15000")
    if amount > MAX_AMOUNT:
        raise ValidationError("금액이 너무 큽니다.", f"{MAX_AMOUNT:,}원 이하로 입력하세요.")
    return amount


def parse_category_name(value: str) -> str:
    value = value.strip().lower()
    if not _CATEGORY_RE.match(value):
        raise ValidationError(
            "카테고리명이 올바르지 않습니다.", "공백과 쉼표 없이 1~30자로 입력하세요. 예: food"
        )
    return value


def parse_tags(value: str) -> list[str]:
    """'meal, lunch,,' -> ['meal', 'lunch'] (중복 제거, 순서 유지)"""
    tags: list[str] = []
    for tag in value.split(","):
        tag = tag.strip()
        if tag and tag not in tags:
            tags.append(tag)
    return tags


def parse_memo(value: str) -> str:
    memo = value.strip()
    if len(memo) > 200:
        raise ValidationError("메모가 너무 깁니다.", "200자 이하로 입력하세요.")
    return memo


def parse_day(value: str) -> int:
    """반복 내역의 '매월 며칠' (1~31)."""
    try:
        day = int(value.strip().removesuffix("일"))
    except ValueError:
        raise ValidationError(f"날짜(일)는 정수여야 합니다: '{value.strip()}'", "1~31 사이 숫자를 입력하세요. 예: 25") from None
    if not 1 <= day <= 31:
        raise ValidationError("날짜(일)는 1~31 사이여야 합니다.", "31처럼 그 달에 없는 날은 그 달의 마지막 날로 생성됩니다.")
    return day


def parse_positive_int(value: str) -> int:
    """-limit, -top 같은 개수 옵션용."""
    try:
        number = int(value)
    except ValueError:
        raise ValidationError(f"정수가 아닙니다: '{value}'", "1 이상의 정수를 입력하세요. 예: 10") from None
    if number <= 0:
        raise ValidationError("1 이상의 정수여야 합니다.", "예: 10")
    return number
