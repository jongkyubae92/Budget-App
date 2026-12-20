"""서비스(비즈니스 로직) 계층.

- 저장소(repository)를 조합해 '가계부 규칙' 을 구현한다.
  예) 등록된 카테고리만 사용 가능, 사용 중인 카테고리는 삭제 불가, 예산 사용률 계산
- input()/print() 를 하지 않는다. (화면은 CLI 계층의 책임)
  그래서 나중에 GUI·웹으로 바꿔도 이 계층은 그대로 재사용할 수 있다.
"""

from __future__ import annotations

import calendar
import csv
import heapq
import io
import shutil
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from budget_app.errors import ConflictError, NotFoundError, ValidationError
from budget_app.models import (
    ApplyResult,
    Budget,
    ImportResult,
    MonthlySummary,
    SearchFilter,
    RecurringRule,
    Transaction,
    format_tx_id,
)
from budget_app.repository import (
    BudgetStore,
    CategoryStore,
    JsonlFile,
    RecurringStore,
    TransactionRepository,
    atomic_write_lines,
)
from budget_app import validators as v

CSV_COLUMNS: tuple[str, ...] = ("date", "type", "category", "amount", "memo", "tags")
CSV_REQUIRED: tuple[str, ...] = ("date", "type", "category", "amount")


class LedgerService:
    """가계부 기능 전체를 제공하는 서비스."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.transactions = TransactionRepository(data_dir / "transactions.jsonl")
        self.categories = CategoryStore(data_dir / "categories.jsonl")
        self.budgets = BudgetStore(data_dir / "budgets.jsonl")
        self.recurring = RecurringStore(data_dir / "recurring.jsonl")

    # ------------------------------------------------------------------ 초기화
    def _files(self) -> tuple[JsonlFile, ...]:
        return (self.transactions.file, self.categories.file, self.budgets.file, self.recurring.file)

    def initialize(self) -> list[str]:
        """저장 파일이 없으면 만들고, 무엇을 했는지 안내 메시지 목록을 돌려준다."""
        notices: list[str] = []
        created = [
            f.path.name
            for f in self._files()
            if f.ensure()
        ]
        if created:
            notices.append(f"저장 파일을 새로 만들었습니다: {self.data_dir} ({', '.join(created)})")
        if self.categories.ensure_defaults():
            notices.append(f"기본 카테고리를 만들었습니다: {', '.join(self.categories.list())}")
        return notices

    # ------------------------------------------------------------------ 거래
    def require_category(self, name: str) -> str:
        name = v.parse_category_name(name)
        if not self.categories.exists(name):
            raise ValidationError(
                f"등록되지 않은 카테고리입니다: '{name}'",
                f"등록된 카테고리: {', '.join(self.categories.list())} "
                f"/ 새로 만들려면: python -m budget_app category add -name {name}",
            )
        return name

    def add_transaction(
        self, *, date: str, type: str, category: str, amount: int, memo: str = "", tags: list[str] | None = None
    ) -> Transaction:
        tx = Transaction(
            id=self.transactions.new_id(),
            type=v.parse_type(type),
            date=v.parse_date(date),
            amount=amount,
            category=self.require_category(category),
            memo=memo,
            tags=list(tags or []),
        )
        self.transactions.add(tx)
        return tx

    @staticmethod
    def _not_found(tx_id: str) -> NotFoundError:
        return NotFoundError(f"없는 데이터입니다: id={tx_id}", "python -m budget_app list 로 id 를 확인하세요.")

    def get_transaction(self, tx_id: str) -> Transaction:
        tx = self.transactions.get(tx_id.strip().upper())
        if tx is None:
            raise self._not_found(tx_id)
        return tx

    def update_transaction(self, tx_id: str, **changes: object) -> tuple[Transaction, Transaction]:
        """바꿀 필드만 넘긴다. (None 인 값은 무시) -> (수정 전, 수정 후)

        입력값을 먼저 검증한 뒤, 파일을 한 번만 읽으면서 찾기와 수정을 함께 처리한다.
        """
        changes = {k: val for k, val in changes.items() if val is not None}
        if not changes:
            raise ValidationError(
                "수정할 항목이 없습니다.", "-date, -type, -category, -amount, -memo, -tags 중 하나 이상을 지정하세요."
            )
        if "category" in changes:
            changes["category"] = self.require_category(str(changes["category"]))
        result = self.transactions.update(
            tx_id.strip().upper(), lambda tx: replace(tx, **changes)  # type: ignore[arg-type]
        )
        if result is None:
            raise self._not_found(tx_id)
        return result

    def delete_transaction(self, tx_id: str) -> Transaction:
        """파일을 한 번만 읽으면서 찾기와 삭제를 함께 처리한다."""
        tx = self.transactions.delete(tx_id.strip().upper())
        if tx is None:
            raise self._not_found(tx_id)
        return tx

    # ------------------------------------------------------------------ 조회
    def iter_matching(self, flt: SearchFilter) -> Iterator[Transaction]:
        """조건에 맞는 거래만 흘려보내는 제너레이터 (파일 순서)."""
        return (tx for tx in self.transactions.iter_all() if flt.matches(tx))

    def newest(self, flt: SearchFilter, limit: int | None) -> list[Transaction]:
        """조건에 맞는 거래를 최신순으로 돌려준다.

        limit 이 있으면 heapq.nlargest 로 '상위 limit 개만' 메모리에 유지한다.
        -> 파일이 100만 줄이어도 -limit 10 이면 메모리에는 최대 10건만 있다.
        """
        stream = self.iter_matching(flt)
        if limit:
            return heapq.nlargest(limit, stream, key=lambda tx: tx.sort_key)
        return sorted(stream, key=lambda tx: tx.sort_key, reverse=True)

    # ------------------------------------------------------------------ 요약
    def summarize(self, month: str, top: int) -> MonthlySummary:
        month = v.parse_month(month)
        income = expense = count = 0
        by_category: dict[str, int] = defaultdict(int)
        # 해당 월 거래만 스트리밍하며 합계를 누적한다.
        for tx in self.iter_matching(month_filter(month)):
            count += 1
            if tx.type == "income":
                income += tx.amount
            else:
                expense += tx.amount
                by_category[tx.category] += tx.amount
        top_expenses = sorted(by_category.items(), key=lambda kv: (-kv[1], kv[0]))[:top]
        budget = self.budgets.get(month)
        return MonthlySummary(
            month=month,
            total_income=income,
            total_expense=expense,
            count=count,
            top_expenses=top_expenses,
            budget=budget.amount if budget else None,
        )

    # ------------------------------------------------------------------ 예산
    def set_budget(self, month: str, amount: int) -> Budget:
        budget = Budget(month=v.parse_month(month), amount=amount)
        self.budgets.set(budget)
        return budget

    def get_budget(self, month: str) -> Budget | None:
        return self.budgets.get(v.parse_month(month))

    def list_budgets(self) -> list[Budget]:
        return list(self.budgets.iter_all())

    # ------------------------------------------------------------------ 카테고리
    def list_categories(self) -> list[tuple[str, int]]:
        """(카테고리명, 사용 중인 거래 수) 목록."""
        usage: dict[str, int] = defaultdict(int)
        for tx in self.transactions.iter_all():
            usage[tx.category] += 1
        return [(name, usage[name]) for name in self.categories.list()]

    def add_category(self, name: str) -> str:
        name = v.parse_category_name(name)
        if self.categories.exists(name):
            raise ConflictError(f"이미 있는 카테고리입니다: '{name}'", "category list 로 목록을 확인하세요.")
        self.categories.add(name)
        return name

    def remove_category(self, name: str, replacement: str | None = None) -> tuple[int, int]:
        """카테고리를 삭제한다.

        사용 중인 거래 또는 반복 규칙이 있으면
          - replacement 가 없으면 삭제를 막는다(ConflictError).
          - replacement 가 있으면 그 거래/규칙의 카테고리를 바꾼 뒤 삭제한다.
        카테고리를 바꾼 (거래 수, 반복 규칙 수) 를 돌려준다.
        """
        name = v.parse_category_name(name)
        if not self.categories.exists(name):
            raise NotFoundError(f"없는 카테고리입니다: '{name}'", "category list 로 목록을 확인하세요.")
        tx_count = self.transactions.count_by_category(name)
        rule_count = self.recurring.count_by_category(name)
        if not (tx_count or rule_count):
            self.categories.remove(name)
            return (0, 0)
        if replacement is None:
            used = ", ".join(
                text for n, text in ((tx_count, f"거래 {tx_count}건"), (rule_count, f"반복 규칙 {rule_count}건")) if n
            )
            raise ConflictError(
                f"'{name}' 카테고리를 사용하는 데이터({used})가 있어 삭제할 수 없습니다.",
                f"대체 카테고리를 지정하세요. 예: category remove -name {name} -replace etc",
            )
        replacement = self.require_category(replacement)
        if replacement == name:
            raise ValidationError("대체 카테고리는 삭제할 카테고리와 달라야 합니다.", "다른 카테고리를 지정하세요.")
        moved = (
            self.transactions.replace_category(name, replacement),
            self.recurring.replace_category(name, replacement),
        )
        self.categories.remove(name)
        return moved

    # ------------------------------------------------------------------ 반복 내역 (보너스)
    def add_recurring(
        self, *, type: str, day: int, category: str, amount: int, memo: str = "", tags: list[str] | None = None
    ) -> RecurringRule:
        rule = RecurringRule(
            id=self.recurring.new_id(),
            type=v.parse_type(type),
            day=day,
            category=self.require_category(category),
            amount=amount,
            memo=memo,
            tags=tuple(tags or ()),
        )
        self.recurring.add(rule)
        return rule

    def list_recurring(self) -> list[RecurringRule]:
        return list(self.recurring.iter_all())

    def remove_recurring(self, rule_id: str) -> RecurringRule:
        rule = self.recurring.get(rule_id.strip().upper())
        if rule is None:
            raise NotFoundError(f"없는 반복 규칙입니다: id={rule_id}", "recurring list 로 id 를 확인하세요.")
        self.recurring.remove(rule.id)
        return rule

    def apply_recurring(self, month: str) -> ApplyResult:
        """month 에 반복 규칙들의 거래를 생성한다.

        - 이미 그 달에 생성된 규칙(거래의 recurring_id 로 확인)은 건너뛴다. -> 여러 번 실행해도 중복 없음
        - day 가 그 달에 없으면(31일, 2월 등) 그 달의 마지막 날로 생성한다.
        - 생성된 거래는 한 번의 원자적 교체로 저장한다. (일부만 저장되는 일 없음)
        """
        month = v.parse_month(month)
        result = ApplyResult(month=month)
        done = {tx.recurring_id for tx in self.iter_matching(month_filter(month)) if tx.recurring_id}
        known = set(self.categories.list())
        year, mon = int(month[:4]), int(month[5:7])
        last_day = calendar.monthrange(year, mon)[1]
        next_no = self.transactions.next_number()

        for rule in self.recurring.iter_all():
            if rule.id in done:
                result.already.append(rule.id)
                continue
            if rule.category not in known:
                result.failed.append(f"{rule.id}: 카테고리 '{rule.category}' 가 삭제되어 생성할 수 없습니다.")
                continue
            result.created.append(
                Transaction(
                    id=format_tx_id(next_no),
                    type=rule.type,
                    date=f"{month}-{min(rule.day, last_day):02d}",
                    amount=rule.amount,
                    category=rule.category,
                    memo=rule.memo,
                    tags=list(rule.tags),
                    recurring_id=rule.id,
                )
            )
            next_no += 1

        if result.created:
            self.transactions.rewrite_appending(result.created)
        return result

    # ------------------------------------------------------------------ CSV
    def import_csv(self, path: Path) -> ImportResult:
        """CSV 를 한 줄씩 검증하며 가져온다. 잘못된 줄은 건너뛰고 이유를 기록한다."""
        if not path.is_file():
            raise NotFoundError(f"가져올 파일이 없습니다: {path}", "-from 에 CSV 파일 경로를 정확히 입력하세요.")

        result = ImportResult()
        known = set(self.categories.list())
        next_no = self.transactions.next_number()

        def valid_rows() -> Iterator[Transaction]:
            nonlocal next_no
            # utf-8-sig: 엑셀이 붙이는 BOM 이 있어도 헤더를 올바르게 읽는다.
            with path.open("r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                header = [h.strip() for h in (reader.fieldnames or [])]
                missing = [c for c in CSV_REQUIRED if c not in header]
                if missing:
                    raise ValidationError(
                        f"CSV 헤더에 필수 컬럼이 없습니다: {', '.join(missing)}",
                        f"첫 줄은 다음과 같아야 합니다: {','.join(CSV_COLUMNS)}",
                    )
                reader.fieldnames = header
                for row in reader:
                    line = reader.line_num
                    try:
                        category = v.parse_category_name(row.get("category") or "")
                        if category not in known:
                            raise ValidationError(f"등록되지 않은 카테고리 '{category}'")
                        tx = Transaction(
                            id=format_tx_id(next_no),
                            date=v.parse_date(row.get("date") or ""),
                            type=v.parse_type(row.get("type") or ""),
                            category=category,
                            amount=v.parse_amount(row.get("amount") or ""),
                            memo=v.parse_memo(row.get("memo") or ""),
                            tags=v.parse_tags(row.get("tags") or ""),
                        )
                    except ValidationError as e:
                        result.skipped += 1
                        result.errors.append(f"{line}행: {e.message}")
                        continue
                    next_no += 1
                    result.imported += 1
                    yield tx

        try:
            # 기존 거래 + 새 거래를 임시 파일에 쓰고 한 번에 교체한다.
            # CSV 중간에서 읽기 오류가 나도 저장 파일에는 '전부 반영' 또는 '전혀 반영 안 됨' 만 남는다.
            self.transactions.rewrite_appending(valid_rows())
        except UnicodeDecodeError:
            raise ValidationError(
                f"CSV 파일을 UTF-8 로 읽을 수 없습니다: {path}", "파일을 UTF-8 인코딩으로 다시 저장하세요."
            ) from None
        return result

    def export_csv(self, path: Path, flt: SearchFilter) -> int:
        """조건에 맞는 거래를 CSV(UTF-8, 헤더 포함)로 저장한다. 저장 건수를 돌려준다."""
        if not (flt.date_from or flt.date_to):
            raise ValidationError(
                "export 에는 기간 조건이 필요합니다.", "-month YYYY-MM 또는 -from YYYY-MM-DD -to YYYY-MM-DD 를 지정하세요."
            )
        count = 0

        def lines() -> Iterator[str]:
            nonlocal count
            yield _csv_line(CSV_COLUMNS)
            for tx in self.iter_matching(flt):
                count += 1
                yield _csv_line((tx.date, tx.type, tx.category, str(tx.amount), tx.memo, ",".join(tx.tags)))

        atomic_write_lines(path, lines(), encoding="utf-8", newline="")
        return count

    # ------------------------------------------------------------------ 백업
    def backup(self) -> Path:
        """세 저장 파일을 data/backups/<타임스탬프>/ 로 복사한다."""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = self.data_dir / "backups" / stamp
        suffix = 1
        while target.exists():  # 1초 안에 여러 번 실행해도 덮어쓰지 않게
            target = self.data_dir / "backups" / f"{stamp}-{suffix}"
            suffix += 1
        target.mkdir(parents=True)
        for f in self._files():
            if f.exists():
                shutil.copy2(f.path, target / f.path.name)
        return target


def _csv_line(values: tuple[str, ...]) -> str:
    """값 튜플을 CSV 한 줄(줄바꿈 포함)로 만든다. 쉼표·따옴표는 csv 모듈이 처리."""
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerow(values)
    return buf.getvalue()


def month_filter(month: str) -> SearchFilter:
    month = v.parse_month(month)
    return SearchFilter(date_from=f"{month}-01", date_to=f"{month}-31")
