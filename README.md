# 나만의 용돈 기입장 (budget_app)

파일 기반 콘솔 가계부입니다. 수입/지출 기록, 수정/삭제, 검색, 월별 요약, 카테고리 관리, 예산 초과 경고, CSV 가져오기/내보내기, 백업을 지원합니다.

- Python 3.10 이상
- 표준 라이브러리만 사용 (`pip install` 필요 없음)

<br>


## 1. 실행 방법

프로젝트 폴더(이 README 가 있는 폴더)에서 터미널로 실행합니다.

```powershell
python -m budget_app <command> [options]
```

> Windows 에서 `python` 이 Microsoft Store 를 띄우면 `py -m budget_app ...` 로 실행하세요.

<br>

---

<br>

### ⑴ 명령(command)

| 명령 | 설명 | 입력 방식 |
| --- | --- | --- |
| `add` | 거래 추가 | 대화형 |
| `list` | 거래 목록 (최신순) | 옵션 |
| `search` | 조건 검색 (최신순) | 옵션 |
| `summary` | 월별 요약 + 예산 사용률 | 옵션 |
| `budget set/show/list` | 월 예산 설정/조회 | 옵션 |
| `category add/list/remove` | 카테고리 관리 | 옵션 (`-name` 을 빼면 대화형) |
| `update` | 거래 수정 | **옵션 방식으로 고정** |
| `delete` | 거래 삭제 | 옵션 |
| `import` / `export` | CSV 가져오기/내보내기 | 옵션 |
| `recurring add/list/remove/apply` | 반복 내역 관리 (보너스) | `add` 는 대화형, 나머지는 옵션 |
| `backup` | 저장 파일 백업 (보너스) | - |

<br>

### ⑵ 옵션(options) 표기 규칙

- 모든 옵션은 리눅스 스타일 **단일 대시 `-`** 로 씁니다. 예: `-help`, `-limit`, `-month`, `-from`, `-to`
- 편의를 위해 `--limit` 처럼 대시 두 개도 같은 옵션으로 받아들입니다.
- 모든 명령에서 `-help` 로 사용법을 볼 수 있습니다. 예: `python -m budget_app search -help`

<br>


### ⑶ 모든 명령에 적용가능한 공통 옵션(options)

| 옵션 | 설명 |
| --- | --- |
| `-help` | 사용법 출력 |
| `-data-dir DIR` | 저장 폴더 변경 (기본값 `./data`) |
| `-time` | 실행 시간 출력 (`@timed` 데코레이터) |

<br>


### ⑷ 특정 명령에만 적용가능한 옵션(options)

| 옵션 | 설명 | 사용가능한 명령 |
| --- | --- | --- |
| `-limit` | 몇 건까지 보여줄지 | list, search |
| `-month` | 어느 달인지 | summary, budget, export, recurring apply |
| `-from` | 시작일 | search, export |
| `-to` | 종료일 | search, export |

<br>

---

<br>

## 2. 저장 파일 위치와 형식

- 기본 위치: `./data` (`-data-dir` 로 변경 가능)
- 형식: **JSONL** (UTF-8, 한 줄에 JSON 객체 하나)
- 필수 파일 3개(`transactions`, `categories`, `budgets`) + 보너스 파일 1개(`recurring`)

<br>

| 파일 | 내용 | 한 줄 예시 |
| --- | --- | --- |
| `transactions.jsonl` | 거래 내역 | `{"id": "TX-000001", "type": "expense", "date": "2024-01-15", "amount": 15000, "category": "food", "memo": "점심", "tags": ["meal"]}` |
| `categories.jsonl` | 카테고리 | `{"name": "food"}` |
| `budgets.jsonl` | 월 예산 | `{"month": "2024-01", "amount": 500000}` |
| `recurring.jsonl` | 반복 내역 규칙 (보너스) | `{"id": "RC-0001", "type": "income", "day": 25, "category": "salary", "amount": 3000000, "memo": "월급", "tags": []}` |
| `app.log` | 실행 로그 (`@log_execution`), 예상 못한 오류의 상세 기록 | - |
| `backups/<타임스탬프>/` | `backup` 명령으로 만든 백업 | - |

<br>

### ⑴ 저장 형식으로 JSONL을 선택한 이유 (CSV와 비교)

과제에서는 JSONL과 CSV 중 하나를 고르도록 했습니다. 두 형식 모두 "한 줄에 데이터 한 건"이라는 점은 같지만, 아래와 같은 차이가 있습니다.

| 비교 항목 | JSONL | CSV |
| --- | --- | --- |
| 한 줄 예시 | `{"date": "2024-01-15", "amount": 15000, "tags": ["meal", "lunch"]}` | `2024-01-15,15000,"meal,lunch"` |
| 숫자와 글자 구분 | ✅ `15000`(숫자)과 `"15000"`(글자)이 구분됩니다. | ❌ 모든 값이 글자로 저장되므로 읽을 때마다 숫자로 바꿔야 합니다. |
| 목록(태그 여러 개) | ✅ `["meal", "lunch"]`처럼 목록을 그대로 저장합니다. | ❌ 한 칸에 `"meal,lunch"`로 묶고 다시 쪼개야 합니다. |
| 쉼표·따옴표·줄바꿈이 들어간 메모 | ✅ JSON 규칙이 자동으로 처리합니다. | ⚠️ 따옴표로 감싸는 규칙을 지켜야 하고, 잘못되면 칸이 밀립니다. |
| 필드 추가 (예: 나중에 넣은 `recurring_id`) | ✅ 필요한 줄에만 필드를 넣으면 됩니다. 예전 줄은 그대로 읽힙니다. | ❌ 헤더가 바뀌므로 기존 파일 전체를 다시 써야 합니다. |
| 손상 범위 | ✅ 한 줄이 깨져도 그 줄만 문제가 됩니다. 몇 번째 줄인지 바로 알려 줄 수 있습니다. | ⚠️ 따옴표가 하나 빠지면 그 뒤의 줄들까지 잘못 읽힐 수 있습니다. |
| 한 줄씩 스트리밍 | ✅ 가능 (`json.loads(한 줄)`) | ✅ 가능 (`csv.reader`) |
| 추가(append) | ✅ 파일 끝에 한 줄만 덧붙입니다. | ✅ 파일 끝에 한 줄만 덧붙입니다. |
| 엑셀로 바로 열기 | ❌ 엑셀에서 바로 표로 보이지 않습니다. | ✅ 엑셀에서 바로 표로 열립니다. |
| 파일 크기 | ⚠️ 줄마다 필드 이름이 반복되어 조금 더 큽니다. | ✅ 값만 저장하므로 더 작습니다. |

<br>

**JSONL을 선택한 이유**

1. **데이터 구조를 그대로 저장할 수 있습니다.** 거래에는 숫자(`amount`)와 목록(`tags`)이 있습니다. JSONL은 이 타입을 그대로 저장하고 그대로 읽습니다. 그래서 저장하고 읽을 때 값을 변환하는 코드가 줄고, 변환 실수도 생기지 않습니다.
2. **기능을 추가하기 쉽습니다.** 실제로 반복 내역 기능을 나중에 추가하면서 거래에 `recurring_id` 필드가 새로 생겼습니다. JSONL에서는 기존 데이터 파일을 고치지 않고도 새 필드를 쓸 수 있었습니다.
3. **파일이 손상돼도 피해가 작습니다.** 한 줄이 깨지면 그 줄만 오류가 나고, 프로그램이 `[오류] ... (7번째 줄)`처럼 위치를 정확히 알려 줍니다.
4. **CSV의 장점은 import/export에서 활용합니다.** 엑셀로 보기 쉬운 점은 CSV의 큰 장점입니다. 그래서 프로그램 내부 저장은 JSONL로 하고, 사람이 보거나 다른 프로그램과 주고받을 때는 `export`/`import` 명령으로 CSV를 사용하도록 나눴습니다.

<br>

### ⑵ 처음 실행할 때

- 저장 파일이 없으면 **자동으로 만들고** `[안내]` 메시지를 출력합니다.
- 카테고리 파일이 비어 있으면 **기본 카테고리를 자동 생성**합니다 (안 A):
  `food, transport, rent, salary, shopping, etc`

<br>

### ⑶ 거래 데이터 규칙

| 필드 | 규칙 |
| --- | --- |
| `id` | `TX-000001` 형식, 자동 증가, 유일 |
| `type` | `income` 또는 `expense` |
| `date` | `YYYY-MM-DD` (실제로 있는 날짜) |
| `amount` | 양의 정수 (`15,000` 처럼 쉼표 입력 허용) |
| `category` | 등록된 카테고리만 허용 |
| `memo` | 선택, 200자 이하 |
| `tags` | 선택, 쉼표로 구분 |
| `recurring_id` | 반복 규칙으로 자동 생성된 거래에만 붙음 (예: `RC-0001`) |

<br>

---

<br>

## 3. 주요 명령 예시

### ⑴ Add (대화형)

```text
$ python -m budget_app add
날짜(YYYY-MM-DD, 엔터=2024-01-15): 2024-13-40
[오류] 존재하지 않는 날짜입니다: 2024-13-40
[힌트] 월은 01~12, 일은 그 달의 마지막 날까지 입력하세요. 예: 2024-01-15
날짜(YYYY-MM-DD, 엔터=2024-01-15): 2024-01-15
타입(income/expense): expense
  (등록된 카테고리: food, transport, rent, salary, shopping, etc)
카테고리: food
금액(양수): 15000
메모(선택): 점심
태그(쉼표로 구분, 없으면 엔터): meal
[저장 완료] id=TX-000001
```

잘못된 값을 넣으면 원인과 힌트를 보여 주고 **그 항목만 다시 입력**받습니다.

<br>

### ⑵ List / Search

```powershell
python -m budget_app list -limit 3
python -m budget_app search -from 2024-01-01 -to 2024-01-31 -type expense
python -m budget_app search -category food -q 점심 -tag meal
```

```text
ID        | 날짜       | 타입    | 카테고리 |      금액 | 메모 | 태그
----------+------------+---------+----------+-----------+------+-----
TX-000001 | 2024-01-15 | expense | food     |    15,000 | 점심 | meal
TX-000002 | 2024-01-14 | income  | salary   | 3,000,000 | 월급 |
```

| Search 옵션 | 의미 |
| --- | --- |
| `-from YYYY-MM-DD` / `-to YYYY-MM-DD` | 기간 (양 끝 포함) |
| `-category` | 카테고리 |
| `-type` | `income` / `expense` |
| `-q` | 메모 키워드 (부분 일치, 대소문자 무시) |
| `-tag` | 태그 (정확히 일치) |
| `-limit N` | 최대 건수 (기본: 전부) |

<br>

### ⑶ Budget + Summary

```text
$ python -m budget_app budget set -month 2024-01 -amount 200000
[저장 완료] 2024-01 예산 200,000원

$ python -m budget_app summary -month 2024-01 -top 3
[2024-01 월별 요약]
총 수입: 3,000,000원
총 지출: 225,000원
잔액: 2,775,000원
예산: 200,000원 (사용률 112.5%)
[경고] 예산을 25,000원 초과했습니다!

지출 TOP 3
1) rent               150,000원 (66.7%)
2) shopping            30,000원 (13.3%)
3) food                25,000원 (11.1%)
```

- 예산 사용률이 80% 이상이면 `[주의]`, 100%를 넘으면 `[경고]` 를 출력합니다.
- 거래가 없는 달은 `데이터 없음` 을 출력합니다.
- `budget show -month 2024-01`, `budget list` 로 조회합니다.

<br>

### ⑷ Category

```powershell
python -m budget_app category add              # 대화형: "카테고리명: " 입력
python -m budget_app category add -name hobby
python -m budget_app category list
python -m budget_app category remove -name hobby
python -m budget_app category remove -name food -replace etc
```

**사용 중인 카테고리 삭제 정책**: 그 카테고리를 쓰는 거래가 있으면 기본적으로 **삭제를 막습니다.**
`-replace <대체카테고리>` 를 주면 해당 거래들의 카테고리를 대체 카테고리로 바꾼 뒤 삭제합니다.
(터미널에서 직접 실행 중이면 대체 카테고리를 그 자리에서 물어봅니다.)

<br>

### ⑸ Update (옵션 방식으로 고정)

```powershell
python -m budget_app update -id TX-000001 -amount 18000 -memo 저녁
python -m budget_app update -id TX-000001 -date 2024-01-16 -category etc -tags "meal,dinner"
python -m budget_app update -id TX-000001 -tags ""        # 태그 비우기
```

`-id` 는 필수이고, `-date -type -category -amount -memo -tags` 중 **지정한 항목만** 바뀝니다. 수정 전/후 내용을 함께 출력합니다.

<br>

### ⑹ Delete

```powershell
python -m budget_app delete -id TX-000001          # 터미널이면 확인 질문
python -m budget_app delete -id TX-000001 -yes     # 확인 없이 삭제
```

없는 id 는 `[오류] 없는 데이터입니다: id=...` 를 출력하고 종료 코드 3 으로 끝납니다.

<br>

### ⑺ Recurring (반복 내역, 보너스)

월급·월세처럼 매달 반복되는 내역을 규칙으로 등록해 두고, 원하는 달에 거래를 한 번에 생성합니다.

```text
$ python -m budget_app recurring add
타입(income/expense): income
매월 며칠(1~31): 25
카테고리: salary
금액(양수): 3000000
메모(선택, 예: 월급/월세): 월급
태그(쉼표로 구분, 없으면 엔터):
[저장 완료] id=RC-0001 (매월 25일 salary 3,000,000원)

$ python -m budget_app recurring list
ID      | 매월 | 타입    | 카테고리 |      금액 | 메모 | 태그
--------+------+---------+----------+-----------+------+-----
RC-0001 | 25일 | income  | salary   | 3,000,000 | 월급 |
RC-0002 | 31일 | expense | rent     |   500,000 | 월세 |

$ python -m budget_app recurring apply -month 2024-02
  [생성] TX-000001 | 2024-02-25 | income | salary | 3,000,000원 | 월급
  [생성] TX-000002 | 2024-02-29 | expense | rent | 500,000원 | 월세
[완료] 2024-02 created=2, already=0, failed=0

$ python -m budget_app recurring apply -month 2024-02
  [건너뜀] RC-0001: 2024-02에 이미 생성됨
  [건너뜀] RC-0002: 2024-02에 이미 생성됨
[완료] 2024-02 created=0, already=2, failed=0

$ python -m budget_app recurring remove -id RC-0002
```

규칙과 예외 처리
- **중복 생성 방지**: 생성된 거래에는 `recurring_id` 가 붙습니다. 같은 달에 같은 규칙의 거래가 이미 있으면 건너뛰므로 `apply` 를 여러 번 실행해도 안전합니다. (생성된 거래를 `delete` 하면 다음 `apply` 때 다시 생성됩니다.)
- **없는 날짜 보정**: 매월 31일 규칙은 2월에는 28일(윤년 29일), 30일까지 있는 달은 30일로 생성합니다.
- **원자적 저장**: 그 달에 생성할 거래를 모두 모은 뒤 한 번의 파일 교체로 저장하므로 일부만 생성되는 일이 없습니다.
- **카테고리 연동**: 규칙이 사용하는 카테고리는 `category remove` 로 바로 지울 수 없고, `-replace` 를 주면 거래와 규칙의 카테고리가 함께 바뀝니다.
- `recurring remove` 로 규칙을 지워도 이미 생성된 거래는 남습니다.

<br>

### ⑻ Import / Export / Backup

```text
$ python -m budget_app import -from samples/import_sample.csv
[완료] imported=5, skipped=0

$ python -m budget_app export -out export.csv -month 2024-01
[완료] export.csv (12 records)

$ python -m budget_app export -out q1.csv -from 2024-01-01 -to 2024-03-31 -type expense

$ python -m budget_app backup
[백업 완료] data\backups\20240115-093000
```

<br>

---

<br>

## 4. Import / Export CSV 스키마

- 인코딩: **UTF-8** (가져올 때는 엑셀이 붙이는 BOM 도 허용), **헤더 포함**
- 컬럼 순서: `date,type,category,amount,memo,tags`

| column | required | 설명 |
| --- | --- | --- |
| date | Y | `YYYY-MM-DD` |
| type | Y | `income` / `expense` |
| category | Y | 등록된 카테고리 |
| amount | Y | 양수 정수 |
| memo | N | 문자열 |
| tags | N | 쉼표(,) 구분 문자열 (CSV 규칙상 `"meal,lunch"` 처럼 따옴표로 감쌈) |

```csv
date,type,category,amount,memo,tags
2024-01-02,income,salary,3000000,1월 월급,
2024-01-05,expense,rent,500000,1월 월세,"fixed,house"
```

- **import**: 줄마다 검증합니다. 잘못된 줄(형식 오류, 등록되지 않은 카테고리 등)은 건너뛰고 `[건너뜀] 3행: 원인` 으로 알려 줍니다. id 는 자동으로 새로 붙습니다.
- **export**: `-month YYYY-MM` 또는 `-from`/`-to` 중 하나는 **반드시** 지정해야 합니다. (`-month` 와 `-from/-to` 는 함께 못 씀) `-category -type -q -tag` 로 더 좁힐 수 있습니다.

<br>

---

<br>

## 5. 오류 처리와 종료 코드

스택트레이스 대신 **원인 + 해결 힌트**를 출력합니다.

```text
[오류] 'food' 카테고리를 사용하는 거래가 2건 있어 삭제할 수 없습니다.
[힌트] 대체 카테고리를 지정하세요. 예: category remove -name food -replace etc
```

| 종료 코드 | 의미 |
| --- | --- |
| 0 | 정상 종료 |
| 1 | 예상하지 못한 오류 (상세 내용은 `data/app.log`) |
| 2 | 입력값/옵션 오류 |
| 3 | 없는 데이터 (없는 id, 없는 파일) |
| 4 | 저장 파일 오류 (손상, 권한 등) |
| 5 | 규칙 위반 (사용 중 카테고리 삭제, 중복 카테고리) |
| 130 | Ctrl+C 로 중단 |

<br>

---

<br>

## 6. 구조 (모듈 분리)

```text
budget_app/
├── __main__.py     진입점 (python -m budget_app)
├── cli.py          CLI 계층: 옵션 해석, 대화형 입력, 출력
├── services.py     서비스 계층: 가계부 규칙 (카테고리 검증, 요약, 예산, import/export, 백업)
├── repository.py   저장소 계층: JSONL 파일 읽기/쓰기, 원자적 교체
├── models.py       모델 계층: Transaction, Budget, Category, SearchFilter, MonthlySummary (dataclass)
├── validators.py   입력 검증 (날짜, 금액, 타입, 카테고리명 ...)
├── decorators.py   공통 관심사 데코레이터 (@handle_errors, @log_execution, @timed)
├── formatter.py    표 정렬 출력 (한글 폭 계산)
└── errors.py       예외 클래스 (원인 + 힌트 + 종료 코드)
```

호출 방향은 **CLI → 서비스 → 저장소 → 파일** 한 방향입니다. 서비스는 `print`/`input` 을 하지 않으므로 화면이 바뀌어도(GUI, 웹) 그대로 재사용할 수 있습니다.

<br>

### ⑴ 설계 포인트

- **제너레이터 스트리밍**: `JsonlFile.stream()` 이 파일을 한 줄씩 `yield` 합니다. `list -limit 10` 은 `heapq.nlargest(10, 스트림)` 으로 최신 10건만 메모리에 유지하므로 파일이 아무리 커도 메모리 사용량이 일정합니다. `summary`, `export` 도 스트리밍하며 합계를 누적하거나 바로 파일에 씁니다.
- **원자적 저장**: `update`, `delete`, 카테고리/예산 변경, `import`, `export` 는 같은 폴더의 임시 파일에 전부 쓴 뒤 `os.replace` 로 한 번에 바꿉니다. 쓰는 도중 프로그램이 죽어도 원본 파일은 깨지지 않습니다.
- **반복 내역**: 규칙(`RecurringRule`)과 실제 거래(`Transaction`)를 분리해 저장하고, 거래의 `recurring_id` 로 '이 달에 이미 만들었는지' 를 판단합니다. 별도의 '적용 기록' 파일이 없어서 두 파일이 서로 어긋날 일이 없습니다.
- **데코레이터**: 각 명령 함수에는 그 명령이 할 일만 있고, 예외 처리·로그·시간 측정은 데코레이터가 맡습니다.
- **타입 힌트**: `def newest(self, flt: SearchFilter, limit: int | None) -> list[Transaction]` 처럼 입출력 계약을 코드에 적어 두어, 잘못된 값 전달을 편집기/`mypy` 가 미리 잡을 수 있습니다.

<br>

### ⑵ 대용량 데이터의 병목 분석과 개선안

#### ① 측정 결과

거래 **20만 건**(파일 크기 25.2MB)을 만들어 명령별 실행 시간과 최대 메모리 사용량을 측정했습니다. (Python 3.15, Windows 11)

| 작업 | 시간 | 최대 메모리 |
| --- | --- | --- |
| `list -limit 10` | 559ms | 0.2MB |
| `search -category food` (limit 없음, 결과 전체 정렬) | 537ms | **19.7MB** |
| `search -category food -limit 10` | 504ms | 0.2MB |
| `summary -month 2020-06` | 513ms | 0.2MB |
| id로 거래 1건 찾기 (`update`/`delete` 내부) | 491ms | 0.2MB |
| 다음 id 계산 (`add` 내부) | 545ms | 0.2MB |
| `update` 1건 (찾기 + 전체 재작성) | **1,906ms** → 개선 후 **1,381ms** (아래 ⑤ 참고) | 0.3MB |
| (참고) 파일을 한 줄씩 읽고 JSON 파싱만 | 360ms | 0.2MB |
| (참고) 파일 줄 수만 세기 (파싱 없음) | 56ms | 0.2MB |

<br>

#### ② 병목 지점

1. **모든 명령이 파일 전체를 읽습니다.** 원하는 데이터가 파일의 어디에 있는지 알려 주는 색인(index)이 없기 때문입니다. 예를 들어 `summary -month 2020-06`에 필요한 거래는 약 1,700건(전체의 1% 미만)인데도 20만 줄을 모두 읽습니다. 그래서 거래 수가 늘어나면 실행 시간도 그만큼 늘어납니다(O(N)).
2. **시간 대부분은 JSON 파싱에 들어갑니다.** 줄을 읽기만 하면 56ms지만 `json.loads`까지 하면 360ms입니다. 전체 시간의 약 85%가 파싱 비용입니다. 조건에 맞지 않아 버릴 줄까지 모두 파싱하고 있습니다.
3. **`add`도 전체를 읽습니다.** 다음 id(`TX-000123`)를 정하려고 파일 전체에서 가장 큰 번호를 찾습니다. 거래 하나를 추가하는 데 545ms가 걸립니다.
4. **`update`/`delete`가 가장 느립니다.** 존재 여부를 확인하려고 파일을 2번 읽고(`get_transaction`, `TransactionRepository.update` 안의 `get`), 마지막으로 파일 전체를 다시 씁니다. 원자적 저장을 위해 1건을 고쳐도 25MB를 전부 다시 쓰는 구조입니다. (중복으로 읽는 부분은 개선했습니다. 아래 ⑤ 참고)
5. **`limit` 없는 `search`는 메모리를 많이 씁니다.** 최신순으로 정렬하려면 결과를 모두 메모리에 모아야 해서 19.7MB를 사용합니다. `-limit`를 주면 `heapq.nlargest`가 상위 N건만 유지하므로 0.2MB로 줄어듭니다.

<br>

#### ③ 개선안

| 병목 | 개선안 | 기대 효과 | 대가 (트레이드오프) |
| --- | --- | --- | --- |
| `add`의 다음 id 계산 | `meta.json`에 마지막 id를 저장합니다. | 전체 스캔 → 파일 1개만 읽음 (O(1)) | 두 파일이 어긋날 수 있으므로, meta가 없거나 이상하면 전체 스캔으로 다시 계산하는 대비책이 필요합니다. |
| id로 찾기 (`update`/`delete`) | **id 색인 파일**(`transactions.idx`)에 `id → 파일 안의 위치(byte offset)`를 저장하고, `seek()`으로 바로 이동합니다. | 찾기 491ms → 수 ms | 파일을 다시 쓸 때마다 색인도 함께 다시 만들어야 합니다. |
| ✅ `update`/`delete`의 중복 스캔 (**적용 완료**) | `get()`을 두 번 부르지 않고, 재작성하면서 대상을 찾았는지 표시합니다. 못 찾으면 임시 파일만 버립니다. | 읽기 3번 → 1번 (1,906ms → 1,381ms) | 없는 id일 때도 파일 끝까지 다시 쓰므로, 오류가 나오기까지 더 오래 걸립니다(약 500ms → 1,350ms). |
| `summary`/`export`의 월 단위 조회 | **월별 파일 분할**(`transactions/2024-01.jsonl`, `2024-02.jsonl` ...)을 적용합니다. 월 자체가 색인 역할을 합니다. | 한 달 조회 시 해당 월 파일만 읽음 (약 1/120) | 파일 수가 늘고, 기간 검색은 여러 파일을 이어서 읽어야 합니다. `update`는 날짜가 바뀌면 파일을 옮겨야 합니다. |
| 같은 달 `summary` 반복 | **월별 집계 캐시**(총수입, 총지출, 카테고리별 합계)를 저장합니다. 거래가 바뀐 달의 캐시만 지웁니다. | 반복 조회 시 파일을 읽지 않음 | 캐시를 지우는 걸 빠뜨리면 틀린 요약이 나옵니다. |
| JSON 파싱 비용 | 파싱 전에 문자열로 먼저 거릅니다. 예: `'"date": "2020-06' in line`인 줄만 `json.loads` | 버릴 줄의 파싱 생략 → 수 배 빨라짐 | 저장 형식(띄어쓰기 등)에 의존하므로, 걸러진 줄은 파싱 후 다시 정확히 검사해야 합니다. |
| `limit` 없는 `search`의 메모리 | 기본 limit(예: 100건)과 페이지 단위 출력(`-page 2`)을 둡니다. | 메모리를 결과 수와 무관하게 일정하게 유지 | 전체 결과를 보려면 여러 번 실행해야 합니다. |
| 근본적인 해결 | 표준 라이브러리 `sqlite3`로 바꾸고 `date`, `category`에 `CREATE INDEX`를 만듭니다. | 색인, 부분 수정, 트랜잭션을 DB가 처리 | 이번 과제는 JSONL/CSV 저장이 조건이므로 적용하지 않았습니다. |

<br>

#### ④ 지금 구조를 유지한 이유

개인 가계부는 하루 10건씩 1년을 써도 약 3,650건입니다. 측정 결과에 비례해 계산하면 이 규모에서 전체 스캔은 **약 10ms**로, 사용자가 느낄 수 없는 수준입니다. 반면 색인과 캐시는 원본 파일과 항상 일치하도록 관리해야 해서, 잘못 만들면 "데이터가 안전한 작은 서비스"라는 목표를 해칠 수 있습니다.

그래서 지금은 **단순한 전체 스캔 + 스트리밍**을 유지하고, 데이터가 커지면 효과 대비 위험이 작은 순서로 도입할 계획입니다.

1. ✅ `update`/`delete`의 중복 스캔 제거 (구조 변경 없음, **적용 완료**)
2. `meta.json`으로 다음 id 저장
3. 월별 파일 분할
4. 그래도 부족하면 `sqlite3`로 전환
<br>

#### ⑤ 적용한 개선: `update`/`delete`의 중복 스캔 제거

**개선 전**에는 `update` 1건에 파일을 3번 읽었습니다.

```text
① service.get_transaction()      → 파일 처음부터 읽으며 id 찾기   (있는지 확인)
② repository.update() 안의 get() → 파일 처음부터 또 읽으며 id 찾기 (또 확인)
③ _rewrite_with()               → 파일 전체를 읽으며 임시 파일에 다시 쓰기
```

**개선 후**에는 ③ 한 번으로 찾기와 수정을 동시에 처리합니다.

```text
③ _rewrite_with() → 한 줄씩 읽으면서 임시 파일에 씀
                    id가 같은 줄을 만나면 수정한 내용으로 씀 (찾았다고 표시)
   끝까지 다 쓴 뒤 → 찾았으면 os.replace 로 교체
                    못 찾았으면 임시 파일만 지우고 원본은 그대로 둠 → "없는 데이터" 오류
```

- 수정한 곳: `repository.py`의 `atomic_write_lines`(`commit_if` 추가), `TransactionRepository.update`/`delete`, `services.py`의 `update_transaction`/`delete_transaction`, `cli.py`의 `cmd_delete`
- `delete`도 같은 방식으로 바꿨습니다. 터미널에서 확인 질문을 할 때만 삭제할 거래를 미리 읽어서 보여 줍니다(`-yes`를 주면 생략).
- 거래 20만 건 기준으로 `update` 1건이 **1,906ms → 1,381ms**(3회 평균)로 약 28% 빨라졌습니다.
- 대가: 없는 id를 수정·삭제하면, 예전에는 찾기만 하고 끝났지만 이제는 파일을 끝까지 다시 써 본 뒤에 오류를 냅니다(약 500ms → 1,350ms). 없는 id를 입력하는 경우는 드물고 원본 파일은 그대로이므로, 정상 경로를 빠르게 하는 쪽을 선택했습니다.

<br>

---

<br>

## 7. 보너스 과제 구현 현황

| 보너스 | 구현 |
| --- | --- |
| 백업 기능 | `backup` 명령 (`data/backups/<타임스탬프>/`) |
| 반복 내역 기능 | `recurring add/list/remove/apply` (`data/recurring.jsonl`) |
| 출력 포맷 테이블 정렬 | `formatter.py` (외부 라이브러리 없이, 한글 2칸 폭 계산) |
| 저장 원자성 강화 | 임시 파일 + `os.replace` (`repository.atomic_write_lines`) |

<br>

---

<br>

## 8. 과제 목표 설명

### ⑴ 파일 기반 저장(JSONL/CSV)으로 CRUD/검색/요약/입출력
① 저장방식 : JSONL
   - 한 줄에 JSON 객체 하나를 쓰는 형식
   - 파일 4개로 나누어 저장
   - 한 줄이 거래 한 건이므로 JSONL을 선택함
   - 추가할 때는 파일 끝에 한 줄만 덧붙이면 되고, 읽을 때도 한 줄씩 읽을 수 있음

```
data/transactions.jsonl  {"id": "TX-000001", "type": "income", "date": "2024-02-10", "amount": 5000000, ...}
data/categories.jsonl    {"name": "food"}
data/budgets.jsonl       {"month": "2024-02", "amount": 300000}
data/recurring.jsonl     {"id": "RC-0001", "day": 10, ...}
```

<br>

② CRUD와 명령의 대응

| 기능 |	명령	| 파일에서 일어나는 일 |
| --- | --- | --- |
| Create | add, import, recurring apply | 파일 끝에 줄 추가 |
| Read | list, search, summary | 한 줄씩 읽으며 걸러냄 |
| Update | update | 전체를 임시 파일에 다시 쓰고 교체 |
| Delete | delete | 해당 줄만 빼고 다시 쓰고 교체 |

<br>

③ 수정·삭제를 안전하게 하는 방법 : repository.py:44의 atomic_write_lines

   - 수정·삭제할 때 원본을 바로 고치지 않고, 임시 파일에 다 쓴 다음 원본과 바꿔치기했습니다. 
   - 그러므로 중간에 프로그램이 꺼져도 데이터가 깨지지 않습니다

```
fd, tmp_name = tempfile.mkstemp(dir=path.parent)   # ① 같은 폴더에 임시 파일
...                                                # ② 임시 파일(새 공책)에 전부 씀
os.replace(tmp_name, path)                         # ③ 원본을 버리고 새 공책으로 한 번에 교체
```

<br>

---
<br>

### ⑵ 계층별 책임 (모델 / 저장소 / 서비스 / CLI)
- 호출은 CLI → 서비스 → 저장소 한 방향입니다. 

```
사용자가 add 입력 → cli가 날짜·금액을 물어봄 → service가 "카테고리 있나?" 검사 → repository가 파일에 저장
```

- 화면, 규칙, 파일을 분리해서 하나를 바꿔도 나머지는 영향을 받지 않습니다
```
화면을 웹사이트로 바꿔도 services.py는 그대로예요
저장 방식을 JSONL에서 엑셀로 바꿔도 repository.py만 고치면 돼요.
예산 경고 기준을 80%에서 90%로 바꿔도 화면 코드는 안 건드려요.
```

```
사용자 입력
   ↓
CLI.py          화면 계층: 옵션 해석, input()으로 묻기, print()로 출력
   ↓
services.py     서비스 계층: 가계부 규칙 ("등록된 카테고리만 사용", "사용 중인 카테고리는 삭제 금지", 예산 사용률 계산)
   ↓
repository.py   저장소 계층: 파일 읽기/쓰기만 담당 (규칙은 모름)
   ↓
models.py       모델 계층: 데이터 모양 정의 (Transaction, Budget ...)
```

<br>

① 예시 : 손님 → 직원 → 요리사 → 창고

```
손님이 창고에 직접 가지 않아요.
창고 담당이 손님한테 말을 걸지 않아요.
```

```
메뉴판 디자인을 바꿔도 요리사는 똑같이 요리해요.
창고를 냉장고로 바꿔도 직원과 요리사는 몰라도 돼요.
요리 레시피를 바꿔도 직원은 똑같이 주문만 받아요.
```

<br>

② 계층을 나누면 좋은 점 (예시)
  - 서비스에는 print와 input이 하나도 없어요. 그래서 나중에 웹이나 GUI로 바꿔도 services.py는 그대로 쓸 수 있어요.
  - 저장 형식을 JSONL에서 CSV나 DB로 바꿔도 고칠 곳은 repository.py뿐이에요.
  - "카테고리 삭제 규칙"을 바꾸고 싶으면 services.py의 remove_category만 보면 돼요. 어디를 고칠지가 명확해요.

<br>

③ 클래스 구성

| 계층	| 클래스 |
| --- | --- |
| 모델	| Transaction, Budget, Category, RecurringRule, SearchFilter, MonthlySummary (dataclass) |
| 저장소	| JsonlFile, TransactionRepository, CategoryStore, BudgetStore, RecurringStore |
| 서비스	| LedgerService |
| CLI	| KoreanArgumentParser + cmd_* 함수들 |

<br>

---
<br>

### ⑶ yield 제너레이터로 스트리밍

핵심 코드: repository.py:86

```
def stream(self) -> Iterator[dict[str, Any]]:
    with self.path.open("r", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)    # 한 줄 읽고 → 넘겨주고 → 멈춤
```

<br>

① 왜 필요할까? (거래가 100만 건이라고 가정)
 - f.readlines()처럼 한 번에 읽으면 100만 건이 전부 메모리에 올라가요.
 - yield를 쓰면 지금 처리 중인 한 줄만 메모리에 있어요.

<br>

② 동작 방식
  - 제너레이터는 값을 하나 yield하고 그 자리에서 멈춰요
  - 다음 값을 달라고 하면(for의 다음 반복) 멈춘 곳부터 이어서 실행해요
  - 그래서 여러 제너레이터를 파이프처럼 연결할 수 있어요.

```
stream()  →  iter_all()  →  iter_matching()  →  newest()
한 줄 읽기    Transaction으로 변환   조건 검사          최신 N개만 유지
```

<br>

③ 실제 활용 예
- list -limit 10: services.py:133에서 heapq.nlargest(10, 스트림)을 써요. 파일이 아무리 커도 메모리에는 최대 10건만 있어요.
- summary: services.py:145에서 거래를 하나씩 받으며 합계만 더해요. 목록을 만들지 않아요.
- export: 한 줄 읽고 바로 CSV에 한 줄 써요.

<br>

---
<br>

### ⑷ 데코레이터

① 문제상황<br>
명령이 add, list, delete, … 이렇게 12개 있어요. <br>
그런데 모든 명령에 똑같이 해야 하는 일이 있어요.<br><br>
⏱ 얼마나 걸렸는지 재기<br>
📝 실행했다고 기록 남기기<br>
🚨 오류 나면 예쁘게 알려 주기<br><br>
이걸 공통관심사라고 하며, "모든 명령에 똑같이 필요한 일"임.<br><br>

② 데코레이터 없이 하면?<br>
똑같은 코드를 12번 복사해야 해요.<br>
나중에 기록 방식을 바꾸려면 12군데를 다 고쳐야 해요.
```
def cmd_add():
    시작시간 = 지금()          # ⏱ 반복
    기록("add 시작")           # 📝 반복
    ...거래 추가...            # ← 진짜 할 일
    기록("add 끝")             # 📝 반복
    print(지금() - 시작시간)    # ⏱ 반복

def cmd_list():
    시작시간 = 지금()          # ⏱ 또 반복
    기록("list 시작")          # 📝 또 반복
    ...목록 출력...            # ← 진짜 할 일
    기록("list 끝")            # 📝 또 반복
    print(지금() - 시작시간)    # ⏱ 또 반복

# ... 이걸 12번 😱
```

<br>

③ 데코레이터를 사용하면?<br>
- 함수를 감싸는 포장지<br>
포장지를 한 번만 만들어 두면 어떤 선물에든 씌울 수 있어요.<br>


- 선물 포장(예시)<br>
선물(진짜 할 일)은 그대로 두고<br>
겉에 포장지(시간 재기, 기록하기)만 씌워요.

```
# 포장지는 딱 한 번만 만든다
def timed(함수):
    def 포장된_함수():
        시작시간 = 지금()
        함수()                       # ← 원래 함수 실행
        print(지금() - 시작시간)
    return 포장된_함수
```

```
# 씌우는 건 @ 한 줄이면 끝
@timed
def cmd_add():
    ...거래 추가...        # ← 진짜 할 일만 남음!

@timed
def cmd_list():
    ...목록 출력...        # ← 진짜 할 일만 남음!
```

- @timed를 붙이면 cmd_add를 실행할 때 자동으로 시간 재기가 같이 돼요.


<br>

④ 이 프로그램에 있는 포장지 (3개)
| 포장지	| 하는 일 |
| --- | --- |
| @timed	| ⏱ 실행 시간 재기 |
| @log_execution	| 📝 data/app.log에 "언제 뭐 실행했는지" 적기 |
| @handle_errors	| 🚨 오류가 나면 무서운 빨간 에러 대신 [오류] … [힌트] …로 보여 주기 |

<br>

---
<br>

### ⑸ 타입 힌트로 입출력 계약 명확히 하기
① 타입 힌트 = 함수에 붙이는 "이름표"
- 함수에 무엇을 넣어야 하고, 뭐가 나오는지 적어 두는 거예요

<br>

- 타입 힌트 없음<br>
뭘 넣어야 해요? 숫자요? 글자요? 🤷<br>
뭐가 나와요?
```
def get(tx_id):
    ...
```

<br>

- 타입 힌트 있음<br>
tx_id: str: 넣는 것은 글자(예: "TX-000001")예요.<br>
-> Transaction | None: 나오는 것은 거래 하나, 아니면 없음(None)이에요.
```
def get(tx_id: str) -> Transaction | None:
    ...
```

<br>

② 얻는 이점
- 실수를 미리 잡아요. 잘못된 걸 넣으면 VS Code가 빨간 줄로 바로 알려 줘요.
- 설명서가 따로 필요 없어요. 이름표만 봐도 뭘 하는 함수인지 알 수 있어요.
- 까먹을 일을 막아요. <br> None이 나올 수 있다고 적혀 있으니, "없는 id면 어떡하지?"를 처리하는 걸 빠뜨리지 않아요.

---

## 9. 실행 화면

### 9-1. category (카테고리 관리)
`category add` 로 카테고리를 추가하고 `category list` 로 목록을 확인합니다.

![category 화면](screenshots/01_category.jpg)

### 9-2. add (거래 추가)
날짜, 타입, 카테고리, 금액, 메모, 태그를 대화형으로 입력하면 생성된 id 를 출력합니다.

![add 화면](screenshots/02_add.jpg)

### 9-3. list (거래 목록)
`-limit 3` 으로 최신순 3건을 표 형태로 출력합니다.

![list 화면](screenshots/03_list.jpg)

### 9-4. budget + summary (예산 + 월별 요약)
월 예산을 저장한 뒤, 월별 요약에서 총수입, 총지출, 잔액, 예산 사용률, 지출 TOP 3 을 확인합니다.

![budget + summary 화면](screenshots/04_budget_summary.jpg)

### 9-5. export / import (CSV 내보내기/가져오기)
2024-01 거래를 `export.csv` 로 내보내고 파일 내용을 확인한 뒤, 샘플 CSV 를 가져옵니다.

![export / import 화면](screenshots/05_export_import.jpg)

### 9-6. 오류 출력
잘못된 날짜를 입력하면 원인과 힌트를 출력하고 날짜를 다시 입력받습니다.

![오류 출력 화면 - 잘못된 날짜](screenshots/06_error_date.jpg)

없는 id 를 삭제하려고 하면 "없는 데이터" 로 처리합니다.

![오류 출력 화면 - 없는 id](screenshots/07_error_delete.jpg)
