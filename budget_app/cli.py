"""CLI(화면) 계층.

- 명령어/옵션 해석(argparse), 대화형 입력(input), 결과 출력(print) 만 담당한다.
- 실제 규칙과 저장은 서비스(LedgerService)에 맡긴다.
- 옵션은 모두 리눅스 스타일 단일 대시 '-' 로 표기한다. (예: -limit, -month)
  편의를 위해 '--limit' 처럼 두 개를 써도 같은 옵션으로 인식한다.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable
from datetime import date as _date
from pathlib import Path
from typing import NoReturn, TypeVar

from budget_app import __version__
from budget_app import formatter as fmt
from budget_app import validators as v
from budget_app.decorators import handle_errors, log_execution, timed
from budget_app.errors import AppError, ConflictError, ValidationError
from budget_app.models import SearchFilter
from budget_app.services import CSV_COLUMNS, LedgerService, month_filter

T = TypeVar("T")
Handler = Callable[[argparse.Namespace, LedgerService], int]

PROG = "python -m budget_app"
DEFAULT_LIMIT = 10
DEFAULT_TOP = 3


# =============================================================================
# argparse 설정
# =============================================================================
class KoreanArgumentParser(argparse.ArgumentParser):
    """옵션 오류를 '[오류] 원인 / [힌트] 해결 방법' 형식으로 출력하는 파서."""

    _TRANSLATIONS: tuple[tuple[str, str], ...] = (
        ("the following arguments are required:", "필수 옵션이 빠졌습니다:"),
        ("unrecognized arguments:", "알 수 없는 인자입니다:"),
        ("expected one argument", "값이 필요합니다"),
        ("invalid choice:", "허용되지 않는 값입니다:"),
        ("argument ", "옵션 "),
    )

    def error(self, message: str) -> NoReturn:
        for en, ko in self._TRANSLATIONS:
            message = message.replace(en, ko)
        print(f"[오류] 명령어/옵션이 올바르지 않습니다: {message}", file=sys.stderr)
        print(f"[힌트] 사용법은 '{self.prog} -help' 로 확인하세요.", file=sys.stderr)
        sys.exit(2)


def _opt(name: str) -> tuple[str, str]:
    """'-limit' 와 '--limit' 를 같은 옵션으로 등록하기 위한 이름 쌍."""
    return (f"-{name}", f"--{name}")


def _arg(parser: argparse.ArgumentParser, name: str, **kwargs: object) -> None:
    parser.add_argument(*_opt(name), **kwargs)  # type: ignore[arg-type]


def _arg_type(parse: Callable[[str], T]) -> Callable[[str], T]:
    """validators 함수를 argparse type 으로 쓸 수 있게 감싼다."""

    def convert(value: str) -> T:
        try:
            return parse(value)
        except ValidationError as e:
            raise argparse.ArgumentTypeError(f"{e.message} {e.hint}".strip()) from None

    convert.__name__ = parse.__name__.replace("parse_", "")
    return convert


DATE = _arg_type(v.parse_date)
MONTH = _arg_type(v.parse_month)
TYPE = _arg_type(v.parse_type)
AMOUNT = _arg_type(v.parse_amount)
POSITIVE = _arg_type(v.parse_positive_int)
CATEGORY = _arg_type(v.parse_category_name)


def _add_common(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """모든 명령에 공통으로 붙는 옵션."""
    parser.add_argument("-h", "-help", "--help", action="help", help="이 도움말을 출력하고 종료")
    _arg(parser, "data-dir", dest="data_dir", default="./data", metavar="DIR",
         help="저장 폴더 (기본값: ./data)")
    _arg(parser, "time", dest="show_time", action="store_true", help="실행 시간을 함께 출력")
    return parser


def _new_command(sub: argparse._SubParsersAction, name: str, help_text: str, handler: Handler,
                 epilog: str = "") -> argparse.ArgumentParser:
    p = sub.add_parser(
        name, help=help_text, description=help_text, epilog=epilog, add_help=False, allow_abbrev=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.set_defaults(handler=handler)
    return p


def _add_filters(p: argparse.ArgumentParser) -> None:
    _arg(p, "from", dest="date_from", type=DATE, metavar="YYYY-MM-DD", help="시작 날짜(포함)")
    _arg(p, "to", dest="date_to", type=DATE, metavar="YYYY-MM-DD", help="끝 날짜(포함)")
    _arg(p, "category", type=CATEGORY, help="카테고리")
    _arg(p, "type", type=TYPE, metavar="income|expense", help="거래 타입")
    _arg(p, "q", dest="keyword", metavar="KEYWORD", help="메모 키워드(부분 일치, 대소문자 무시)")
    _arg(p, "tag", help="태그(정확히 일치)")


def build_parser() -> argparse.ArgumentParser:
    root = KoreanArgumentParser(
        prog=PROG,
        description="나만의 용돈 기입장 - 파일 기반 콘솔 가계부",
        epilog=f"각 명령의 사용법: {PROG} <command> -help",
        add_help=False,
        allow_abbrev=False,
    )
    root.add_argument("-h", "-help", "--help", action="help", help="이 도움말을 출력하고 종료")
    root.add_argument("-version", "--version", action="version", version=f"budget_app {__version__}")
    sub = root.add_subparsers(dest="command", metavar="<command>")

    # add ---------------------------------------------------------------
    p = _new_command(sub, "add", "거래 추가 (대화형 입력)", cmd_add,
                     f"예) {PROG} add  -> 날짜/타입/카테고리/금액/메모/태그를 차례로 입력")
    _add_common(p)

    # list --------------------------------------------------------------
    p = _new_command(sub, "list", "거래 목록 (최신순)", cmd_list, f"예) {PROG} list -limit 5")
    _arg(p, "limit", type=POSITIVE, default=DEFAULT_LIMIT, metavar="N",
         help=f"출력할 최대 건수 (기본값: {DEFAULT_LIMIT})")
    _add_common(p)

    # search ------------------------------------------------------------
    p = _new_command(sub, "search", "거래 검색 (최신순)", cmd_search,
                     f"예) {PROG} search -from 2024-01-01 -to 2024-01-31 -category food -q 점심")
    _add_filters(p)
    _arg(p, "limit", type=POSITIVE, metavar="N", help="출력할 최대 건수 (기본값: 전부)")
    _add_common(p)

    # summary -----------------------------------------------------------
    p = _new_command(sub, "summary", "월별 요약 (수입/지출/잔액/지출 TOP N/예산 사용률)", cmd_summary,
                     f"예) {PROG} summary -month 2024-01 -top 3")
    _arg(p, "month", type=MONTH, required=True, metavar="YYYY-MM", help="요약할 월")
    _arg(p, "top", type=POSITIVE, default=DEFAULT_TOP, metavar="N", help=f"지출 TOP N (기본값: {DEFAULT_TOP})")
    _add_common(p)

    # budget ------------------------------------------------------------
    p = _new_command(sub, "budget", "월 예산 설정/조회", cmd_budget,
                     f"예) {PROG} budget set -month 2024-01 -amount 500000\n"
                     f"    {PROG} budget show -month 2024-01\n"
                     f"    {PROG} budget list")
    p.add_argument("action", choices=("set", "show", "list"), help="set | show | list")
    _arg(p, "month", type=MONTH, metavar="YYYY-MM", help="대상 월 (set/show 에 필수)")
    _arg(p, "amount", type=AMOUNT, metavar="금액", help="예산 금액 (set 에 필수)")
    _add_common(p)

    # category ----------------------------------------------------------
    p = _new_command(sub, "category", "카테고리 관리 (add/list/remove)", cmd_category,
                     f"예) {PROG} category add            (대화형으로 이름 입력)\n"
                     f"    {PROG} category add -name hobby\n"
                     f"    {PROG} category list\n"
                     f"    {PROG} category remove -name hobby\n"
                     f"    {PROG} category remove -name hobby -replace etc  (사용 중인 거래는 etc 로 이동)")
    p.add_argument("action", choices=("add", "list", "remove"), help="add | list | remove")
    _arg(p, "name", type=CATEGORY, help="카테고리명 (생략하면 대화형 입력)")
    _arg(p, "replace", type=CATEGORY, metavar="CATEGORY",
         help="remove 시 사용 중인 거래를 옮길 대체 카테고리")
    _add_common(p)

    # update ------------------------------------------------------------
    p = _new_command(sub, "update", "거래 수정 (옵션 방식: 바꿀 항목만 지정)", cmd_update,
                     f"예) {PROG} update -id TX-000012 -amount 18000 -memo 저녁\n"
                     f"    {PROG} update -id TX-000012 -tags \"\"   (태그 비우기)")
    _arg(p, "id", dest="tx_id", required=True, metavar="ID", help="수정할 거래 id (예: TX-000012)")
    _arg(p, "date", type=DATE, metavar="YYYY-MM-DD")
    _arg(p, "type", type=TYPE, metavar="income|expense")
    _arg(p, "category", type=CATEGORY)
    _arg(p, "amount", type=AMOUNT, metavar="금액")
    _arg(p, "memo", type=_arg_type(v.parse_memo))
    _arg(p, "tags", type=v.parse_tags, metavar="TAG1,TAG2", help="쉼표로 구분 (빈 문자열이면 태그 삭제)")
    _add_common(p)

    # delete ------------------------------------------------------------
    p = _new_command(sub, "delete", "거래 삭제", cmd_delete, f"예) {PROG} delete -id TX-000012")
    _arg(p, "id", dest="tx_id", required=True, metavar="ID", help="삭제할 거래 id")
    _arg(p, "yes", action="store_true", help="삭제 확인 질문 없이 바로 삭제")
    _add_common(p)

    # import ------------------------------------------------------------
    p = _new_command(sub, "import", "CSV 가져오기", cmd_import,
                     f"예) {PROG} import -from import.csv\n"
                     f"CSV 헤더: {','.join(CSV_COLUMNS)} (UTF-8, date/type/category/amount 필수)")
    _arg(p, "from", dest="source", required=True, metavar="CSV", help="가져올 CSV 파일 경로")
    _add_common(p)

    # export ------------------------------------------------------------
    p = _new_command(sub, "export", "CSV 내보내기 (-month 또는 -from/-to 필수)", cmd_export,
                     f"예) {PROG} export -out export.csv -month 2024-01\n"
                     f"    {PROG} export -out q1.csv -from 2024-01-01 -to 2024-03-31 -type expense")
    _arg(p, "out", required=True, metavar="CSV", help="저장할 CSV 파일 경로")
    _arg(p, "month", type=MONTH, metavar="YYYY-MM", help="내보낼 월")
    _add_filters(p)
    _add_common(p)

    # recurring ---------------------------------------------------------
    p = _new_command(sub, "recurring", "반복 내역 관리 (add/list/remove/apply)", cmd_recurring,
                     f"예) {PROG} recurring add                  (대화형: 타입/매월 며칠/카테고리/금액/메모/태그)\n"
                     f"    {PROG} recurring list\n"
                     f"    {PROG} recurring remove -id RC-0001\n"
                     f"    {PROG} recurring apply -month 2024-02   (그 달의 거래를 자동 생성, 중복 생성 안 함)")
    p.add_argument("action", choices=("add", "list", "remove", "apply"), help="add | list | remove | apply")
    _arg(p, "id", dest="rule_id", metavar="ID", help="remove 할 규칙 id (예: RC-0001)")
    _arg(p, "month", type=MONTH, metavar="YYYY-MM", help="apply 할 월")
    _add_common(p)

    # backup ------------------------------------------------------------
    p = _new_command(sub, "backup", "저장 파일 백업 (data/backups/<타임스탬프>/)", cmd_backup,
                     f"예) {PROG} backup")
    _add_common(p)

    return root


# =============================================================================
# 대화형 입력 도우미
# =============================================================================
def ask(label: str, parse: Callable[[str], T], *, default: str | None = None) -> T:
    """올바른 값이 들어올 때까지 다시 묻는다. 오류 시 원인 + 힌트를 보여 준다."""
    while True:
        try:
            raw = input(f"{label}: ")
        except EOFError:
            print()
            raise AppError("입력이 중간에 끝났습니다.", "모든 항목을 입력하세요. (취소하려면 Ctrl+C)") from None
        if not raw.strip() and default is not None:
            raw = default
        try:
            return parse(raw)
        except ValidationError as e:
            print(f"[오류] {e.message}")
            if e.hint:
                print(f"[힌트] {e.hint}")


def confirm(question: str) -> bool:
    try:
        return input(f"{question} (y/N): ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def print_categories(service: LedgerService) -> None:
    names = [name for name, _ in service.list_categories()]
    print(f"  (등록된 카테고리: {', '.join(names) if names else '없음'})")


# =============================================================================
# 명령 핸들러: (args, service) -> 종료 코드
# =============================================================================
@log_execution
@timed
def cmd_add(args: argparse.Namespace, service: LedgerService) -> int:
    today = _date.today().isoformat()
    date = ask(f"날짜(YYYY-MM-DD, 엔터={today})", v.parse_date, default=today)
    tx_type = ask("타입(income/expense)", v.parse_type)
    print_categories(service)
    category = ask("카테고리", service.require_category)
    amount = ask("금액(양수)", v.parse_amount)
    memo = ask("메모(선택)", v.parse_memo)
    tags = ask("태그(쉼표로 구분, 없으면 엔터)", v.parse_tags)
    tx = service.add_transaction(date=date, type=tx_type, category=category, amount=amount, memo=memo, tags=tags)
    print(f"[저장 완료] id={tx.id}")
    return 0


@log_execution
@timed
def cmd_list(args: argparse.Namespace, service: LedgerService) -> int:
    txs = service.newest(SearchFilter(), args.limit)
    if not txs:
        print("등록된 거래가 없습니다. 'add' 명령으로 첫 거래를 추가해 보세요.")
        return 0
    print(fmt.transactions_table(txs))
    print(f"\n최신순 {len(txs)}건 (최대 {args.limit}건 표시, -limit N 으로 변경)")
    return 0


def _filter_from_args(args: argparse.Namespace) -> SearchFilter:
    if args.date_from and args.date_to and args.date_from > args.date_to:
        raise ValidationError("-from 날짜가 -to 날짜보다 늦습니다.", "예: -from 2024-01-01 -to 2024-01-31")
    return SearchFilter(
        date_from=args.date_from,
        date_to=args.date_to,
        category=args.category,
        type=args.type,
        keyword=args.keyword,
        tag=args.tag,
    )


@log_execution
@timed
def cmd_search(args: argparse.Namespace, service: LedgerService) -> int:
    txs = service.newest(_filter_from_args(args), args.limit)
    if not txs:
        print("조건에 맞는 거래가 없습니다.")
        return 0
    print(fmt.transactions_table(txs))
    print(f"\n검색 결과 {len(txs)}건 (최신순)")
    return 0


@log_execution
@timed
def cmd_summary(args: argparse.Namespace, service: LedgerService) -> int:
    print(fmt.summary_text(service.summarize(args.month, args.top), args.top))
    return 0


@log_execution
@timed
def cmd_budget(args: argparse.Namespace, service: LedgerService) -> int:
    if args.action == "list":
        budgets = service.list_budgets()
        if not budgets:
            print("설정된 예산이 없습니다.")
        for b in budgets:
            print(f"- {b.month}: {fmt.won(b.amount)}")
        return 0

    if not args.month:
        raise ValidationError(f"budget {args.action} 에는 -month 가 필요합니다.", "예: -month 2024-01")
    if args.action == "show":
        budget = service.get_budget(args.month)
        print(f"{args.month} 예산: {fmt.won(budget.amount)}" if budget else f"{args.month} 예산이 설정되지 않았습니다.")
        return 0

    if args.amount is None:
        raise ValidationError("budget set 에는 -amount 가 필요합니다.", "예: budget set -month 2024-01 -amount 500000")
    budget = service.set_budget(args.month, args.amount)
    print(f"[저장 완료] {budget.month} 예산 {fmt.won(budget.amount)}")
    return 0


@log_execution
@timed
def cmd_category(args: argparse.Namespace, service: LedgerService) -> int:
    if args.action == "list":
        rows = service.list_categories()
        if not rows:
            print("등록된 카테고리가 없습니다. 'category add' 로 추가하세요.")
        for name, used in rows:
            print(f"- {name}" + (f"  (거래 {used}건)" if used else ""))
        return 0

    name = args.name or ask("카테고리명", v.parse_category_name)

    if args.action == "add":
        print(f"[저장 완료] category={service.add_category(name)}")
        return 0

    # remove
    replacement = args.replace
    try:
        moved = service.remove_category(name, replacement)
    except ConflictError as e:
        if replacement is not None or not sys.stdin.isatty():
            raise
        # 대화형 터미널이면 대체 카테고리를 바로 물어본다.
        print(f"[알림] {e.message}")
        print_categories(service)
        try:
            replacement = ask("대체 카테고리(취소하려면 Ctrl+C)", service.require_category)
        except AppError:
            raise e from None  # 입력이 없으면 원래의 '삭제 불가' 오류로 끝낸다.
        moved = service.remove_category(name, replacement)
    tx_moved, rules_moved = moved
    if tx_moved:
        print(f"[알림] 거래 {tx_moved}건의 카테고리를 '{name}' -> '{replacement}' 로 변경했습니다.")
    if rules_moved:
        print(f"[알림] 반복 규칙 {rules_moved}건의 카테고리를 '{name}' -> '{replacement}' 로 변경했습니다.")
    print(f"[삭제 완료] category={v.parse_category_name(name)}")
    return 0


@log_execution
@timed
def cmd_update(args: argparse.Namespace, service: LedgerService) -> int:
    before, after = service.update_transaction(
        args.tx_id, date=args.date, type=args.type, category=args.category,
        amount=args.amount, memo=args.memo, tags=args.tags,
    )
    print(f"[수정 완료] id={after.id}")
    print("  이전:" + fmt.transaction_detail(before)[1:])
    print("  이후:" + fmt.transaction_detail(after)[1:])
    return 0


@log_execution
@timed
def cmd_delete(args: argparse.Namespace, service: LedgerService) -> int:
    if not args.yes and sys.stdin.isatty():
        # 확인 질문을 할 때만 미리 읽어서 보여 준다. (없으면 NotFoundError)
        print(fmt.transaction_detail(service.get_transaction(args.tx_id)))
        if not confirm("이 거래를 삭제할까요?"):
            print("[취소] 삭제하지 않았습니다.")
            return 0
    tx = service.delete_transaction(args.tx_id)  # 없으면 NotFoundError
    print(f"[삭제 완료] id={tx.id}")
    return 0


@log_execution
@timed
def cmd_import(args: argparse.Namespace, service: LedgerService) -> int:
    result = service.import_csv(Path(args.source))
    for message in result.errors[:20]:
        print(f"  [건너뜀] {message}")
    if len(result.errors) > 20:
        print(f"  ... 외 {len(result.errors) - 20}건")
    print(f"[완료] imported={result.imported}, skipped={result.skipped}")
    if result.skipped:
        print("[힌트] 등록되지 않은 카테고리는 'category add' 로 먼저 추가한 뒤 다시 가져오세요.")
    return 0


@log_execution
@timed
def cmd_export(args: argparse.Namespace, service: LedgerService) -> int:
    if args.month and (args.date_from or args.date_to):
        raise ValidationError("-month 와 -from/-to 는 함께 쓸 수 없습니다.", "둘 중 하나만 지정하세요.")
    flt = _filter_from_args(args)
    if args.month:
        m = month_filter(args.month)
        flt = SearchFilter(m.date_from, m.date_to, flt.category, flt.type, flt.keyword, flt.tag)
    out = Path(args.out)
    count = service.export_csv(out, flt)
    print(f"[완료] {out} ({count} records)")
    return 0


@log_execution
@timed
def cmd_recurring(args: argparse.Namespace, service: LedgerService) -> int:
    if args.action == "add":
        tx_type = ask("타입(income/expense)", v.parse_type)
        day = ask("매월 며칠(1~31)", v.parse_day)
        print_categories(service)
        category = ask("카테고리", service.require_category)
        amount = ask("금액(양수)", v.parse_amount)
        memo = ask("메모(선택, 예: 월급/월세)", v.parse_memo)
        tags = ask("태그(쉼표로 구분, 없으면 엔터)", v.parse_tags)
        rule = service.add_recurring(type=tx_type, day=day, category=category, amount=amount, memo=memo, tags=tags)
        print(f"[저장 완료] id={rule.id} (매월 {rule.day}일 {rule.category} {fmt.won(rule.amount)})")
        print(f"[힌트] 'recurring apply -month YYYY-MM' 으로 원하는 달에 거래를 생성하세요.")
        return 0

    if args.action == "list":
        rules = service.list_recurring()
        if not rules:
            print("등록된 반복 내역이 없습니다. 'recurring add' 로 추가하세요.")
            return 0
        print(fmt.table(
            ("ID", "매월", "타입", "카테고리", "금액", "메모", "태그"),
            [[r.id, f"{r.day}일", r.type, r.category, f"{r.amount:,}", r.memo, ",".join(r.tags)] for r in rules],
        ))
        return 0

    if args.action == "remove":
        if not args.rule_id:
            raise ValidationError("recurring remove 에는 -id 가 필요합니다.", "예: recurring remove -id RC-0001")
        rule = service.remove_recurring(args.rule_id)
        print(f"[삭제 완료] id={rule.id} (이미 생성된 거래는 그대로 남습니다)")
        return 0

    # apply
    if not args.month:
        raise ValidationError("recurring apply 에는 -month 가 필요합니다.", "예: recurring apply -month 2024-02")
    result = service.apply_recurring(args.month)
    for tx in result.created:
        print(f"  [생성] {tx.id} | {tx.date} | {tx.type} | {tx.category} | {fmt.won(tx.amount)} | {tx.memo}")
    for rule_id in result.already:
        print(f"  [건너뜀] {rule_id}: {result.month}에 이미 생성됨")
    for message in result.failed:
        print(f"  [실패] {message}")
    print(f"[완료] {result.month} created={len(result.created)}, "
          f"already={len(result.already)}, failed={len(result.failed)}")
    if result.failed:
        print("[힌트] 'recurring remove' 로 규칙을 지우고 올바른 카테고리로 다시 등록하세요.")
    return 0


@log_execution
@timed
def cmd_backup(args: argparse.Namespace, service: LedgerService) -> int:
    target = service.backup()
    print(f"[백업 완료] {target}")
    print("[힌트] 복원하려면 이 폴더의 .jsonl 파일을 데이터 폴더로 복사해 덮어쓰세요.")
    return 0


# =============================================================================
# 진입점
# =============================================================================
def setup_logging(data_dir: Path) -> None:
    """실행 로그는 화면이 아니라 data/app.log 파일에만 남긴다."""
    logger = logging.getLogger("budget_app")
    if any(isinstance(h, logging.FileHandler) for h in logger.handlers):
        return
    data_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(data_dir / "app.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


@handle_errors
def main(argv: list[str] | None = None) -> int:
    # Windows 콘솔에서도 한글이 깨지지 않도록 출력 인코딩을 UTF-8 로 맞춘다.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0

    data_dir = Path(args.data_dir)
    setup_logging(data_dir)
    service = LedgerService(data_dir)
    for notice in service.initialize():
        print(f"[안내] {notice}")

    handler: Handler = args.handler
    return handler(args, service)
