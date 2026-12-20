"""공통 관심사(cross-cutting concern) 데코레이터.

명령 함수(add, list, ...) 안에는 '그 명령이 할 일' 만 남기고,
모든 명령에 똑같이 필요한 일은 여기서 한 번만 구현해 씌운다.

    @handle_errors   예외 -> '[오류] 원인 / [힌트] 해결 방법' 출력 + 종료 코드 변환
    @log_execution   실행 시작/종료/결과를 data/app.log 에 기록
    @timed           실행 시간 측정 (-time 옵션을 주면 화면에도 출력)
"""

from __future__ import annotations

import functools
import logging
import sys
import time
from collections.abc import Callable
from typing import ParamSpec

from budget_app.errors import AppError

P = ParamSpec("P")
logger = logging.getLogger("budget_app")


def _command_name(args: tuple[object, ...]) -> str:
    """명령 함수의 첫 번째 인자(argparse.Namespace)에서 명령 이름을 꺼낸다."""
    ns = args[0] if args else None
    name = getattr(ns, "command", None) or "?"
    sub = getattr(ns, "action", None)
    return f"{name} {sub}" if sub else str(name)


def handle_errors(func: Callable[P, int]) -> Callable[P, int]:
    """예외를 잡아 스택트레이스 대신 '원인 + 힌트' 를 출력하고 종료 코드를 돌려준다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        try:
            return func(*args, **kwargs)
        except AppError as e:
            print(f"[오류] {e.message}", file=sys.stderr)
            if e.hint:
                print(f"[힌트] {e.hint}", file=sys.stderr)
            logger.warning("failed: %s (%s)", e.message, type(e).__name__)
            return e.exit_code
        except KeyboardInterrupt:
            print("\n[중단] 사용자가 실행을 취소했습니다. 저장되지 않은 내용은 반영되지 않았습니다.", file=sys.stderr)
            logger.warning("interrupted by user")
            return 130
        except OSError as e:
            print(f"[오류] 파일을 읽거나 쓸 수 없습니다: {e.strerror} ({e.filename})", file=sys.stderr)
            print("[힌트] 경로가 맞는지, 다른 프로그램(엑셀 등)이 파일을 열고 있지 않은지, 권한이 있는지 확인하세요.", file=sys.stderr)
            logger.exception("os error")
            return 4
        except Exception as e:  # noqa: BLE001 - 마지막 안전망
            print(f"[오류] 예상하지 못한 오류가 발생했습니다: {type(e).__name__}: {e}", file=sys.stderr)
            print("[힌트] 같은 문제가 반복되면 data/app.log 의 상세 기록을 확인하세요.", file=sys.stderr)
            # 스택트레이스는 화면이 아니라 로그 파일에만 남긴다.
            logger.exception("unexpected error")
            return 1

    return wrapper


def log_execution(func: Callable[P, int]) -> Callable[P, int]:
    """명령 실행 시작과 종료 코드를 로그 파일에 남긴다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        name = _command_name(args)
        logger.info("start: %s", name)
        code = func(*args, **kwargs)
        logger.info("end: %s (exit=%s)", name, code)
        return code

    return wrapper


def timed(func: Callable[P, int]) -> Callable[P, int]:
    """실행 시간을 측정한다. 명령에 -time 옵션이 있으면 화면에도 출력한다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        start = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.info("elapsed: %s %.1fms", _command_name(args), elapsed_ms)
            if args and getattr(args[0], "show_time", False):
                print(f"(실행 시간: {elapsed_ms:.1f}ms)")

    return wrapper
