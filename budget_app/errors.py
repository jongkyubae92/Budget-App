"""애플리케이션 예외 정의.

모든 예외는 '원인(message)' 과 '해결 힌트(hint)' 를 함께 가진다.
CLI 의 예외 처리 데코레이터가 이 두 값을 사용자에게 보여 주고,
exit_code 로 프로세스를 종료한다. (스택트레이스는 출력하지 않는다)

종료 코드 규칙
    0  정상 종료
    1  예상하지 못한 오류
    2  입력값/옵션 오류 (ValidationError, argparse 오류)
    3  대상 데이터 없음 (NotFoundError)
    4  저장 파일 오류 (StorageError)
    5  규칙 위반 (사용 중인 카테고리 삭제 등, ConflictError)
  130  사용자가 Ctrl+C 로 중단
"""

from __future__ import annotations


class AppError(Exception):
    """사용자에게 보여 줄 수 있는 모든 오류의 부모 클래스."""

    exit_code: int = 1

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class ValidationError(AppError):
    """날짜 형식, 음수 금액 등 입력값이 잘못된 경우."""

    exit_code = 2


class NotFoundError(AppError):
    """없는 id, 없는 파일 등을 요청한 경우."""

    exit_code = 3


class StorageError(AppError):
    """저장 파일이 손상되었거나 읽고 쓸 수 없는 경우."""

    exit_code = 4


class ConflictError(AppError):
    """사용 중인 카테고리 삭제처럼 데이터 규칙을 어기는 경우."""

    exit_code = 5
