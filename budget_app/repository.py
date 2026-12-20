"""저장소(파일 I/O) 계층.

저장 포맷은 JSONL(한 줄에 JSON 객체 하나) 이다.
    data/transactions.jsonl   거래 내역
    data/categories.jsonl     카테고리
    data/budgets.jsonl        월 예산
    data/recurring.jsonl      반복 내역 규칙 (보너스)

핵심 설계
1) 읽기는 항상 제너레이터(yield)로 한 줄씩 스트리밍한다.
   -> 파일이 수십만 줄이어도 메모리에는 '지금 처리 중인 한 줄' 만 올라간다.
2) 수정/삭제는 '임시 파일에 전부 다시 쓰고 os.replace 로 교체' 한다(원자적 교체).
   -> 쓰는 도중 프로그램이 죽어도 원본 파일은 깨지지 않는다.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import replace
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from budget_app.errors import StorageError
from budget_app.models import (
    Budget,
    Category,
    RecurringRule,
    Transaction,
    format_rc_id,
    format_tx_id,
    parse_rc_number,
    parse_tx_number,
)

DEFAULT_CATEGORIES: tuple[str, ...] = ("food", "transport", "rent", "salary", "shopping", "etc")


# ---------------------------------------------------------------------------
# 공통 유틸: 원자적 쓰기
# ---------------------------------------------------------------------------
def atomic_write_lines(
    path: Path,
    lines: Iterable[str],
    encoding: str = "utf-8",
    newline: str | None = None,
    commit_if: Callable[[], bool] | None = None,
) -> bool:
    """lines 를 같은 폴더의 임시 파일에 쓴 뒤 os.replace 로 한 번에 교체한다.

    os.replace 는 같은 드라이브 안에서 원자적으로 동작하므로,
    다른 프로세스는 '이전 파일' 또는 '완성된 새 파일' 중 하나만 보게 된다.

    commit_if 를 주면, 다 쓴 뒤 그 결과가 False 일 때 교체하지 않고 임시 파일만 버린다.
    (예: 수정할 id 를 끝까지 못 찾은 경우) 교체했으면 True 를 돌려준다.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline=newline) as tmp:
            for line in lines:
                tmp.write(line)
            tmp.flush()
            os.fsync(tmp.fileno())  # 디스크에 실제로 기록된 것을 보장
        if commit_if is not None and not commit_if():
            os.remove(tmp_name)  # 바뀐 것이 없으면 원본을 건드리지 않는다.
            return False
        os.replace(tmp_name, path)
        return True
    except BaseException:
        # 실패하면 임시 파일만 지우고 원본은 그대로 둔다.
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
        raise


class JsonlFile:
    """JSONL 파일 하나를 다루는 저수준 클래스."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def exists(self) -> bool:
        return self.path.exists()

    def ensure(self) -> bool:
        """파일이 없으면 빈 파일을 만든다. 새로 만들었으면 True."""
        if self.path.exists():
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch()
        return True

    def is_empty(self) -> bool:
        return not self.path.exists() or self.path.stat().st_size == 0

    def stream(self) -> Iterator[dict[str, Any]]:
        """한 줄씩 읽어 dict 로 yield 한다. (파일 전체를 메모리에 올리지 않음)"""
        if not self.path.exists():
            return
        with self.path.open("r", encoding="utf-8") as f:
            for line_no, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    raise StorageError(
                        f"저장 파일이 손상되었습니다: {self.path} ({line_no}번째 줄)",
                        "해당 줄을 직접 고치거나 삭제하세요. backup 폴더에 백업이 있다면 복원할 수 있습니다.",
                    ) from None
                if not isinstance(record, dict):
                    raise StorageError(
                        f"저장 파일 형식이 올바르지 않습니다: {self.path} ({line_no}번째 줄)",
                        "각 줄은 JSON 객체({...})여야 합니다.",
                    )
                yield record

    def append(self, records: Iterable[dict[str, Any]]) -> int:
        """레코드를 파일 끝에 덧붙인다. 추가한 건수를 돌려준다."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        with self.path.open("a", encoding="utf-8") as f:
            for record in records:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
                count += 1
        return count

    def rewrite(self, records: Iterable[dict[str, Any]], commit_if: Callable[[], bool] | None = None) -> bool:
        """레코드 전체로 파일을 원자적으로 다시 쓴다. 교체했으면 True.

        records 에 self.stream() 기반 제너레이터를 넘겨도 된다.
        (원본을 읽으면서 임시 파일에 쓰고, 다 읽은 뒤 교체하기 때문)
        """
        return atomic_write_lines(
            self.path, (json.dumps(r, ensure_ascii=False) + "\n" for r in records), commit_if=commit_if
        )


# ---------------------------------------------------------------------------
# 거래 저장소
# ---------------------------------------------------------------------------
class TransactionRepository:
    def __init__(self, path: Path) -> None:
        self.file = JsonlFile(path)

    def iter_all(self) -> Iterator[Transaction]:
        for record in self.file.stream():
            try:
                yield Transaction.from_dict(record)
            except (KeyError, ValueError, TypeError):
                raise StorageError(
                    f"거래 데이터에 필수 필드가 없거나 값이 잘못되었습니다: {record}",
                    f"{self.file.path} 파일에서 해당 줄을 확인하세요.",
                ) from None

    def next_number(self) -> int:
        """다음에 쓸 id 번호. 파일을 스트리밍하며 최댓값만 기억한다."""
        return max((parse_tx_number(tx.id) for tx in self.iter_all()), default=0) + 1

    def get(self, tx_id: str) -> Transaction | None:
        return next((tx for tx in self.iter_all() if tx.id == tx_id), None)

    def add(self, tx: Transaction) -> None:
        self.file.append([tx.to_dict()])

    def add_many(self, txs: Iterable[Transaction]) -> int:
        return self.file.append(tx.to_dict() for tx in txs)

    def rewrite_appending(self, txs: Iterable[Transaction]) -> int:
        """기존 거래 뒤에 txs 를 붙인 결과로 파일을 원자적으로 교체한다. 추가 건수를 돌려준다."""
        added = 0

        def records() -> Iterator[dict[str, Any]]:
            nonlocal added
            yield from self.file.stream()
            for tx in txs:
                added += 1
                yield tx.to_dict()

        self.file.rewrite(records())
        return added

    def new_id(self) -> str:
        return format_tx_id(self.next_number())

    def _rewrite_with(self, transform: Callable[[Transaction], Transaction | None]) -> int:
        """모든 거래에 transform 을 적용해 원자적으로 다시 쓴다.

        파일은 '한 번만' 읽는다. 읽으면서 바로 임시 파일에 쓰고,
        바뀐 거래가 하나도 없으면 교체하지 않고 임시 파일만 버린다.
        transform 이 None 을 돌려주면 그 거래는 삭제된다.
        바뀌거나 삭제된 건수를 돌려준다.
        """
        changed = 0

        def records() -> Iterator[dict[str, Any]]:
            nonlocal changed
            for tx in self.iter_all():
                new_tx = transform(tx)
                if new_tx is not tx:
                    changed += 1
                if new_tx is not None:
                    yield new_tx.to_dict()

        self.file.rewrite(records(), commit_if=lambda: changed > 0)
        return changed

    def update(
        self, tx_id: str, change: Callable[[Transaction], Transaction]
    ) -> tuple[Transaction, Transaction] | None:
        """tx_id 거래에 change 를 적용한다. 파일은 한 번만 읽는다.

        (수정 전, 수정 후) 를 돌려주고, 없는 id 면 파일을 건드리지 않고 None 을 돌려준다.
        """
        result: tuple[Transaction, Transaction] | None = None

        def transform(tx: Transaction) -> Transaction:
            nonlocal result
            if tx.id != tx_id:
                return tx
            after = change(tx)
            result = (tx, after)
            return after

        self._rewrite_with(transform)
        return result

    def delete(self, tx_id: str) -> Transaction | None:
        """tx_id 거래를 삭제한다. 파일은 한 번만 읽는다.

        삭제한 거래를 돌려주고, 없는 id 면 파일을 건드리지 않고 None 을 돌려준다.
        """
        deleted: Transaction | None = None

        def transform(tx: Transaction) -> Transaction | None:
            nonlocal deleted
            if tx.id != tx_id:
                return tx
            deleted = tx
            return None

        self._rewrite_with(transform)
        return deleted

    def count_by_category(self, name: str) -> int:
        return sum(1 for tx in self.iter_all() if tx.category == name)

    def replace_category(self, old: str, new: str) -> int:
        def transform(tx: Transaction) -> Transaction:
            if tx.category != old:
                return tx
            return replace(tx, category=new)

        return self._rewrite_with(transform)


# ---------------------------------------------------------------------------
# 카테고리 저장소
# ---------------------------------------------------------------------------
class CategoryStore:
    def __init__(self, path: Path) -> None:
        self.file = JsonlFile(path)

    def ensure_defaults(self) -> bool:
        """카테고리 파일이 비어 있으면 기본 카테고리를 만든다. (정책: 안 A)

        새로 만들었으면 True 를 돌려준다.
        """
        if not self.file.is_empty():
            return False
        self.file.rewrite(Category(name).to_dict() for name in DEFAULT_CATEGORIES)
        return True

    def list(self) -> list[str]:
        # 카테고리는 수십 개 수준이라 목록으로 돌려줘도 부담이 없다.
        return [Category.from_dict(r).name for r in self.file.stream()]

    def exists(self, name: str) -> bool:
        return any(Category.from_dict(r).name == name for r in self.file.stream())

    def add(self, name: str) -> None:
        self.file.append([Category(name).to_dict()])

    def remove(self, name: str) -> None:
        self.file.rewrite(r for r in self.file.stream() if Category.from_dict(r).name != name)


# ---------------------------------------------------------------------------
# 예산 저장소
# ---------------------------------------------------------------------------
class BudgetStore:
    def __init__(self, path: Path) -> None:
        self.file = JsonlFile(path)

    def iter_all(self) -> Iterator[Budget]:
        for record in self.file.stream():
            yield Budget.from_dict(record)

    def get(self, month: str) -> Budget | None:
        return next((b for b in self.iter_all() if b.month == month), None)

    def set(self, budget: Budget) -> None:
        """같은 달 예산이 있으면 교체, 없으면 추가(upsert). 월 순으로 정렬해 저장."""
        others = [b for b in self.iter_all() if b.month != budget.month]
        others.append(budget)
        others.sort(key=lambda b: b.month)
        self.file.rewrite(b.to_dict() for b in others)


# ---------------------------------------------------------------------------
# 반복 내역 규칙 저장소 (보너스)
# ---------------------------------------------------------------------------
class RecurringStore:
    def __init__(self, path: Path) -> None:
        self.file = JsonlFile(path)

    def iter_all(self) -> Iterator[RecurringRule]:
        for record in self.file.stream():
            try:
                yield RecurringRule.from_dict(record)
            except (KeyError, ValueError, TypeError):
                raise StorageError(
                    f"반복 내역 데이터가 올바르지 않습니다: {record}",
                    f"{self.file.path} 파일에서 해당 줄을 확인하세요.",
                ) from None

    def new_id(self) -> str:
        return format_rc_id(max((parse_rc_number(r.id) for r in self.iter_all()), default=0) + 1)

    def get(self, rule_id: str) -> RecurringRule | None:
        return next((r for r in self.iter_all() if r.id == rule_id), None)

    def add(self, rule: RecurringRule) -> None:
        self.file.append([rule.to_dict()])

    def remove(self, rule_id: str) -> bool:
        if self.get(rule_id) is None:
            return False
        self.file.rewrite(r.to_dict() for r in self.iter_all() if r.id != rule_id)
        return True

    def count_by_category(self, name: str) -> int:
        return sum(1 for r in self.iter_all() if r.category == name)

    def replace_category(self, old: str, new: str) -> int:
        count = self.count_by_category(old)
        if count:
            self.file.rewrite(
                (replace(r, category=new) if r.category == old else r).to_dict() for r in self.iter_all()
            )
        return count
