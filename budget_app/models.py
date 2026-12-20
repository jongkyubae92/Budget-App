"""데이터 모델(데이터 구조) 계층.

파일 I/O 나 화면 출력 코드는 들어가지 않는다.
'데이터가 어떤 모양인지' 와 'dict <-> 객체 변환' 만 책임진다.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

TRANSACTION_TYPES: tuple[str, ...] = ("income", "expense")
ID_PREFIX = "TX-"


def format_tx_id(number: int) -> str:
    """정수 번호를 'TX-000012' 형태의 id 로 바꾼다."""
    return f"{ID_PREFIX}{number:06d}"


def parse_tx_number(tx_id: str) -> int:
    """'TX-000012' -> 12. 형식이 다르면 0 을 돌려준다."""
    if not tx_id.startswith(ID_PREFIX):
        return 0
    digits = tx_id[len(ID_PREFIX):]
    return int(digits) if digits.isdigit() else 0


@dataclass
class Transaction:
    """거래 1건."""

    id: str
    type: str  # "income" | "expense"
    date: str  # YYYY-MM-DD
    amount: int  # 양의 정수(원)
    category: str
    memo: str = ""
    tags: list[str] = field(default_factory=list)
    recurring_id: str = ""  # 반복 규칙으로 자동 생성된 거래면 그 규칙 id (예: RC-0001)

    @property
    def month(self) -> str:
        """YYYY-MM"""
        return self.date[:7]

    @property
    def sort_key(self) -> tuple[str, int]:
        """최신순 정렬 기준: 날짜가 같으면 나중에 등록된(id 가 큰) 거래가 먼저."""
        return (self.date, parse_tx_number(self.id))

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if not data["recurring_id"]:
            del data["recurring_id"]  # 직접 입력한 거래에는 필드를 남기지 않는다.
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Transaction:
        tags = data.get("tags") or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]
        return cls(
            id=str(data["id"]),
            type=str(data["type"]),
            date=str(data["date"]),
            amount=int(data["amount"]),
            category=str(data["category"]),
            memo=str(data.get("memo") or ""),
            tags=[str(t) for t in tags],
            recurring_id=str(data.get("recurring_id") or ""),
        )


RECURRING_PREFIX = "RC-"


def format_rc_id(number: int) -> str:
    return f"{RECURRING_PREFIX}{number:04d}"


def parse_rc_number(rc_id: str) -> int:
    digits = rc_id[len(RECURRING_PREFIX):] if rc_id.startswith(RECURRING_PREFIX) else ""
    return int(digits) if digits.isdigit() else 0


@dataclass(frozen=True)
class RecurringRule:
    """반복 내역 규칙. 예) 매월 25일 salary 3,000,000원 수입.

    day 가 그 달의 마지막 날보다 크면(예: 31일인데 2월) 그 달의 마지막 날로 생성한다.
    """

    id: str
    type: str
    day: int  # 1~31
    category: str
    amount: int
    memo: str = ""
    tags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["tags"] = list(self.tags)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RecurringRule:
        return cls(
            id=str(data["id"]),
            type=str(data["type"]),
            day=int(data["day"]),
            category=str(data["category"]),
            amount=int(data["amount"]),
            memo=str(data.get("memo") or ""),
            tags=tuple(str(t) for t in data.get("tags") or []),
        )


@dataclass
class ApplyResult:
    """recurring apply 결과."""

    month: str
    created: list[Transaction] = field(default_factory=list)
    already: list[str] = field(default_factory=list)  # 이미 생성되어 건너뛴 규칙 id
    failed: list[str] = field(default_factory=list)  # "RC-0001: 원인"


@dataclass(frozen=True)
class Budget:
    """월 예산."""

    month: str  # YYYY-MM
    amount: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Budget:
        return cls(month=str(data["month"]), amount=int(data["amount"]))


@dataclass(frozen=True)
class Category:
    """카테고리."""

    name: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Category:
        return cls(name=str(data["name"]))


@dataclass(frozen=True)
class SearchFilter:
    """검색/내보내기 조건. 값이 None 이면 그 조건은 적용하지 않는다."""

    date_from: str | None = None  # YYYY-MM-DD (포함)
    date_to: str | None = None  # YYYY-MM-DD (포함)
    category: str | None = None
    type: str | None = None
    keyword: str | None = None  # 메모 키워드
    tag: str | None = None

    def matches(self, tx: Transaction) -> bool:
        # YYYY-MM-DD 는 문자열 비교만으로 날짜 순서 비교가 된다.
        if self.date_from and tx.date < self.date_from:
            return False
        if self.date_to and tx.date > self.date_to:
            return False
        if self.category and tx.category != self.category:
            return False
        if self.type and tx.type != self.type:
            return False
        if self.keyword and self.keyword.lower() not in tx.memo.lower():
            return False
        if self.tag and self.tag.lower() not in (t.lower() for t in tx.tags):
            return False
        return True


@dataclass
class MonthlySummary:
    """월별 요약 결과."""

    month: str
    total_income: int
    total_expense: int
    count: int
    top_expenses: list[tuple[str, int]]
    budget: int | None

    @property
    def balance(self) -> int:
        return self.total_income - self.total_expense

    @property
    def usage_rate(self) -> float | None:
        """예산 대비 지출 비율(%)."""
        if not self.budget:
            return None
        return self.total_expense / self.budget * 100

    @property
    def over_budget(self) -> bool:
        return self.budget is not None and self.total_expense > self.budget


@dataclass
class ImportResult:
    imported: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)  # "3행: 원인" 형태
