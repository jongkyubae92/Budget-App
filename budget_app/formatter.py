"""출력 포맷터.

외부 라이브러리 없이 문자열만으로 표를 정렬한다.
한글은 터미널에서 2칸을 차지하므로 unicodedata 로 '화면 폭' 을 계산한다.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence

from budget_app.models import MonthlySummary, Transaction

TX_HEADERS: tuple[str, ...] = ("ID", "날짜", "타입", "카테고리", "금액", "메모", "태그")
RIGHT_ALIGNED = {"금액"}
MAX_CELL_WIDTH = 24


def display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def truncate(text: str, width: int) -> str:
    if display_width(text) <= width:
        return text
    out, used = "", 0
    for ch in text:
        w = display_width(ch)
        if used + w > width - 1:
            break
        out += ch
        used += w
    return out + "…"


def pad(text: str, width: int, right: bool = False) -> str:
    gap = " " * (width - display_width(text))
    return gap + text if right else text + gap


def won(amount: int) -> str:
    return f"{amount:,}원"


def table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    cells = [[truncate(c, MAX_CELL_WIDTH) for c in row] for row in rows]
    widths = [display_width(h) for h in headers]
    for row in cells:
        for i, c in enumerate(row):
            widths[i] = max(widths[i], display_width(c))

    def line(row: Sequence[str]) -> str:
        return " | ".join(pad(c, widths[i], headers[i] in RIGHT_ALIGNED) for i, c in enumerate(row)).rstrip()

    sep = "-+-".join("-" * w for w in widths)
    return "\n".join([line(headers), sep, *(line(r) for r in cells)])


def tx_row(tx: Transaction) -> list[str]:
    return [tx.id, tx.date, tx.type, tx.category, f"{tx.amount:,}", tx.memo, ",".join(tx.tags)]


def transactions_table(txs: Sequence[Transaction]) -> str:
    return table(TX_HEADERS, [tx_row(tx) for tx in txs])


def transaction_detail(tx: Transaction) -> str:
    return (
        f"  id={tx.id} | {tx.date} | {tx.type} | {tx.category} | {won(tx.amount)}"
        f" | 메모: {tx.memo or '-'} | 태그: {','.join(tx.tags) or '-'}"
    )


def summary_text(s: MonthlySummary, top: int) -> str:
    lines = [f"[{s.month} 월별 요약]"]
    if s.count == 0:
        lines.append("데이터 없음 (이 달에 등록된 거래가 없습니다)")
        if s.budget is not None:
            lines.append(f"예산: {won(s.budget)} (사용률 0.0%)")
        return "\n".join(lines)

    lines += [
        f"총 수입: {won(s.total_income)}",
        f"총 지출: {won(s.total_expense)}",
        f"잔액: {won(s.balance)}",
    ]
    if s.budget is None:
        lines.append("예산: 미설정 (budget set -month YYYY-MM -amount 금액 으로 설정)")
    else:
        lines.append(f"예산: {won(s.budget)} (사용률 {s.usage_rate:.1f}%)")
        if s.over_budget:
            lines.append(f"[경고] 예산을 {won(s.total_expense - s.budget)} 초과했습니다!")
        elif s.usage_rate is not None and s.usage_rate >= 80:
            lines.append(f"[주의] 예산의 {s.usage_rate:.1f}%를 사용했습니다. 남은 예산 {won(s.budget - s.total_expense)}")

    lines.append("")
    lines.append(f"지출 TOP {top}")
    if not s.top_expenses:
        lines.append("  (지출 없음)")
    for rank, (category, amount) in enumerate(s.top_expenses, start=1):
        share = amount / s.total_expense * 100 if s.total_expense else 0
        lines.append(f"{rank}) {pad(category, 12)} {won(amount):>14} ({share:.1f}%)")
    return "\n".join(lines)
