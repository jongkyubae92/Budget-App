"""나만의 용돈 기입장(콘솔 가계부) 패키지.

실행: python -m budget_app <command> [options]
"""

import logging

__version__ = "1.0.0"

# 로그 설정이 아직 안 된 상태에서 logger.exception() 이 호출되어도
# 콘솔에 스택트레이스가 찍히지 않도록 NullHandler 를 기본으로 달아 둔다.
logging.getLogger(__name__).addHandler(logging.NullHandler())
