# docstate

Markdown에 적힌 사실을 JSON에서 생성하고, 사본이 어긋나면 빌드를 실패시킵니다.

[![test](https://github.com/XinBuilds/docstate/actions/workflows/test.yml/badge.svg)](https://github.com/XinBuilds/docstate/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/docstate.svg)](https://pypi.org/project/docstate/)

| 언어 | README |
|---|---|
| English | [README.md](https://github.com/XinBuilds/docstate/blob/main/README.md) |
| 简体中文 | [README.zh-CN.md](https://github.com/XinBuilds/docstate/blob/main/README.zh-CN.md) |
| 繁體中文 | [README.zh-TW.md](https://github.com/XinBuilds/docstate/blob/main/README.zh-TW.md) |
| 日本語 | [README.ja.md](https://github.com/XinBuilds/docstate/blob/main/README.ja.md) |
| 한국어 | 이 페이지 |

상태 페이지에는 "28회"라고 적혀 있습니다. JSON에는 31이 들어 있습니다. 페이지는 최신처럼 보이기 때문에 아무도 눈치채지 못합니다. `docstate`는 JSON에서 마커로 감싼 블록을 생성하고 CI에서 검사합니다. 두 값이 다르면 `check --strict`가 종료 코드 1로 파일, 줄, 기대값, 실제 값을 출력합니다.

- `render`는 `BEGIN GENERATED`와 `END GENERATED` 사이만 바꾸고 나머지 바이트는 그대로 둡니다.
- `check`는 생성 블록과 JSON을 비교하고 `docstate.toml`에서 켠 규칙을 실행합니다.
- `doctor`는 각 규칙이 몇 개 파일을 대상으로 했는지 보여 주고, 0개면 경고합니다.
- Python 3.11+ 표준 라이브러리만 사용합니다. 실행 시 의존성은 없습니다.

## 사용할 때

스크립트가 JSON을 만들고, 그 주변 Markdown은 사람이 고칠 때 `docstate`를 씁니다. 프로젝트 README, 상태 페이지, 설계 메모가 같은 숫자를 반복하는 경우가 전형적입니다.

페이지 전체를 생성하거나 링크 검사·문장 검사만 필요하면 쓰지 않습니다.

## 설치

```sh
pipx install docstate
```

기존 환경에서는 `pip install docstate`를 씁니다.

## 60초 예제

```sh
git clone https://github.com/XinBuilds/docstate.git
cd docstate
cp -r examples/basic /tmp/docstate-demo
cd /tmp/docstate-demo

docstate check --config docstate.toml --strict
# 종료 코드 0: 블록이 facts/status.json과 일치

# facts/status.json의 "runs"를 28에서 31로 변경
docstate check --config docstate.toml --strict
# 종료 코드 1: docs/status.md를 출력, 기대값 31, 실제 값 28

docstate render --config docstate.toml
docstate check --config docstate.toml --strict
# 종료 코드 0
```

예제는 네 부분으로 이루어집니다.

```
facts/status.json       직접 만든 스크립트가 출력하는 값
templates/status.md     {{ status.runs }} 같은 자리표시자가 있는 Markdown
docs/status.md          표시가 있는 블록을 포함한 문서
docstate.toml           블록을 facts 파일과 템플릿에 연결하는 설정
```

문서에는 생성 범위를 주석 한 쌍으로 감쌉니다.

```markdown
<!-- BEGIN GENERATED: status-summary -->
- Runs: 28
- Intervened: 3
<!-- END GENERATED: status-summary -->
```

`render`는 이 주석 줄 사이만 바꿉니다. 주석은 렌더링된 Markdown에 나오지 않습니다.

## 설정

최소 `docstate.toml`:

```toml
version = 1
dialect = "scalar-v1"

[[facts]]
id = "status"
path = "facts/status.json"

[[blocks]]
id = "status-summary"
file = "docs/status.md"
facts = "status"
template = "templates/status.md"
```

경로는 설정 파일 기준입니다. 사실 파일은 설정 디렉터리 밖에 둘 수 있고 읽기 전용으로 다룹니다. `file`과 `template`은 `.md`, `facts`는 `.json`으로 끝나야 합니다. 심볼릭 링크는 거부합니다.

`scalar-v2`는 표 행을 만들기 위한 줄 단위 반복을 추가합니다.

```markdown
| Check | Status |
|---|---|
{% for item in checks %}
| {{ item.name }} | {{ item.status }} |
{% endfor %}
```

반복 태그는 줄 전체를 차지해야 합니다. 반복 원본은 JSON 배열이어야 합니다. `if`, 중첩 반복, 인덱스, 표현식, 함수 호출은 구현하지 않았습니다. 템플릿은 코드를 실행하지 않습니다.

## `check`가 확인하는 것

모든 규칙은 `docstate.toml`의 경로에만 적용됩니다. 0개 파일에만 걸리는 규칙은 설정 오류이고 `doctor`가 보고합니다.

| 규칙 | 확인하는 내용 |
|---|---|
| 생성 블록 | 블록 내용이 템플릿과 JSON의 생성 결과와 다름 |
| 상대 링크 | 인라인 링크나 이미지가 없는 파일을 가리킴 |
| frontmatter | 필수 필드 누락, 잘못된 `status`, owner의 `project_stage` 불일치, BOM, 본문만 바뀌고 status 검토 누락 |
| freshness | 날짜 필드가 변경 로그의 최신 날짜 제목보다 오래됨 |
| 커밋 앵커 | `external HEAD=<sha>`가 설정한 저장소와 경로에 맞지 않음 |
| 금지 문구 | 상태 문구가 allow 목록 밖에 나옴 |
| 필수 텍스트 | 문서에 지정한 텍스트 패턴이 없음 |
| 키 범위 | frontmatter 키가 허용되지 않은 파일에 있음 |
| 참조 포인터 | registry 경로가 `repo`, `external`, `vault` 루트에서 해석되지 않음 |
| 유형별 frontmatter | 문서가 해당 유형의 schema와 맞지 않음 |
| 카탈로그 | 목차 페이지와 디렉터리 구조가 맞지 않음 |

`check --json`은 개수와 각 finding의 severity, kind, path, line, field, message를 반환합니다. `doctor --json`은 규칙별 대상 수를 반환합니다.

## CI에 연결

```yaml
- run: pipx install docstate
- run: docstate check --config docstate.toml --strict
```

`--strict`는 error 수준 finding이 있으면 종료 코드 1을 반환합니다. warning은 출력만 하고 빌드를 실패시키지 않습니다. 규칙을 옮길 때는 먼저 `warn`으로 돌리고 기준을 정리한 뒤 `error`로 바꿀 수 있습니다.

pre-commit을 쓰는 경우:

```yaml
repos:
  - repo: https://github.com/XinBuilds/docstate
    rev: v0.3.1
    hooks:
      - id: docstate
```

hook은 저장소 루트에서 `docstate check --strict`를 실행합니다. 검사 범위는 docstate 설정이 정하므로 파일 목록은 쓰지 않습니다.

## 제한

- `check`는 네트워크에 접속하지 않습니다.
- 링크 검사는 인라인 상대 파일 링크만 다룹니다. 외부 링크와 앵커는 [lychee](https://lychee.cli.rs/)를 쓰세요.
- 문장 규칙은 범위 밖입니다. 표현과 스타일은 [Vale](https://vale.sh/)를 쓰세요.
- `docstate`가 증명하는 것은 문서와 JSON의 일치입니다. JSON과 현실의 일치를 증명하지 않습니다. JSON을 만드는 스크립트를 따로 테스트하세요.
- 생성 블록에는 타임스탬프를 넣지 않습니다. 시간이 필요하면 커밋 시각을 쓰세요.
- `render`는 모든 대상을 검증한 뒤 원자적으로 바꿉니다. 잠금 파일은 없습니다. 같은 트리에 `render`를 병렬로 실행하지 마세요.
- CI는 Ubuntu와 Windows의 Python 3.11–3.13을 대상으로 합니다. macOS는 코드에서 지원하지만 CI 매트릭스에는 없습니다. 실제 Windows 저장소에서는 경로와 줄바꿈 문제가 남을 수 있습니다. 제보를 환영합니다.

## 문서

- [예제](https://github.com/XinBuilds/docstate/tree/main/examples)
- [변경 로그](https://github.com/XinBuilds/docstate/blob/main/CHANGELOG.md)
- [릴리스 절차](https://github.com/XinBuilds/docstate/blob/main/RELEASING.md)
- [Issues](https://github.com/XinBuilds/docstate/issues)

## 라이선스

MIT. [LICENSE](https://github.com/XinBuilds/docstate/blob/main/LICENSE)를 참고하세요.
