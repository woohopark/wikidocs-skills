# wikidocs-skills

Antigravity 원격 에이전트(Remote Agents — iPad, 모바일, 웹, 데스크톱, CLI)에서 위키독스(WikiDocs) 책·페이지·블로그를 조회·검색·작성·수정할 수 있는 **프로젝트 전용 스킬 저장소**입니다.

[ychoi-kr/wikidocs-mcp](https://github.com/ychoi-kr/wikidocs-mcp)와 동일한 위키독스 공식 API(`https://wikidocs.net/napi`) 규격을 따르며, 외부 패키지 설치 없이 **Python 3 표준 라이브러리만**으로 즉시 실행됩니다.

## 구조

```text
wikidocs-skills/
├── README.md
├── AGENTS.md                                  # 프로젝트 전용 보안·작업 규칙
├── .agents/
│   └── skills/
│       └── wikidocs/
│           ├── SKILL.md                       # 위키독스 스킬 지침서
│           ├── scripts/
│           │   └── wikidocs_cli.py            # /napi 전체 기능 CLI (표준 라이브러리 전용)
│           └── references/
│               └── formatting_guide.md        # 위키독스 책 마크다운 포매팅 가이드
└── tests/
    └── test_wikidocs_cli.py                   # 표준 unittest 검증 스위트
```

## 프로젝트 격리 설계

- 스킬이 저장소 내부 `.agents/skills/wikidocs/`에 위치하므로, 이 저장소가 연결된 **`wikidocs` 프로젝트 안에서만** 자동으로 로드됩니다.
- 전역(Global) 스킬에는 등록되지 않아 다른 프로젝트 대화에 영향을 주지 않습니다.

## 보안 (API 토큰 관리)

- 저장소나 파일(`.env` 등)에 API 토큰을 절대 저장하지 않습니다.
- 원격 환경에서 `WIKIDOCS_API_TOKEN`은 허용 호스트가 `wikidocs.net`으로 제한된 **Network secret**으로만 주입합니다.
  - 채팅 내 보안 자격 증명 카드(Credential Card)로 바로 등록하거나,
  - 웹(`antigravity.google.com`)의 **`wikidocs` Project Settings > Environment > Network secrets**에서 프로젝트 전용으로 등록할 수 있습니다.

## 제공 기능 (총 18개)

### 책 관리 (11개)
- `list-books`: 내가 작성한 책 목록 조회
- `book-info`: 책 기본 정보 조회 및 로컬 캐시 저장
- `book-structure`: 책 목차 구조 요약 (`--max-depth`)
- `search-pages`: 제목·본문 관련도 기반 키워드 검색
- `cache-status`: 책 캐시 상태 확인
- `get-page`: 특정 페이지 원문 조회
- `create-page`: 새 페이지 생성
- `update-page`: 기존 페이지 안전 수정 (변경분 확인 + 미전달 필드 보존 + `--dry-run`)
- `renumber-pages`: 섹션 번호 일괄 변경 (기본 `--dry-run` diff 미리보기, `--apply`로 반영)
- `upload-page-image`: 페이지 이미지 업로드
- `validate-content`: 위키독스 마크다운 포매팅 규칙 사전 검사

### 블로그 관리 (6개)
- `blog-profile`: 내 블로그 프로필 조회
- `blog-list`: 블로그 포스트 목록 조회
- `get-blog`: 특정 블로그 포스트 조회
- `create-blog`: 새 블로그 포스트 작성
- `update-blog`: 기존 블로그 포스트 안전 수정
- `upload-blog-image`: 블로그 이미지 업로드

### 레퍼런스 (1개)
- `formatting-guide` / `.agents/skills/wikidocs/references/formatting_guide.md`: 위키독스 책 전용 마크다운 가이드

## 테스트 실행

```bash
python3 -m unittest discover -s tests -v
```
