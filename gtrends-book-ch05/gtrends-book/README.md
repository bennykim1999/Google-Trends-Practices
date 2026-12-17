# 검색창에 남긴 흔적: 구글 트렌드로 사회를 재는 법 — 실습 코드

## 5장. 한 영상의 댓글, 최신순과 인기순은 다른 표본이다

### Codespaces 에서 실행

1. 저장소에서 **Code → Codespaces → Create codespace** 를 누른다. 컨테이너가 열리면 `requirements.txt` 가 자동으로 설치된다.
2. API 키를 등록한다. 둘 중 하나.
   - 저장소 **Settings → Secrets and variables → Codespaces → New repository secret** 에 `YT_API_KEY` 로 등록(권장. 코드와 로그에 키가 남지 않는다). 등록 뒤 Codespace 를 다시 시작한다.
   - 터미널에서 `export YT_API_KEY=여기에키` (그 터미널에서만 유효).
3. 터미널에서:
   ```bash
   python scripts/ch05_comments_compare.py --video 영상ID --n 500
   ```
4. 화면에 표의 열 줄이 탭 구분으로 찍히고, `data/` 에 댓글 CSV 와 표 CSV 가 남는다. `data/*.csv` 는 `.gitignore` 에 있어 커밋되지 않는다(댓글 원문은 개인 글이다).

### 키 만들기
Google Cloud Console → 프로젝트 → API 및 서비스 → 라이브러리에서 **YouTube Data API v3** 사용 설정 → 사용자 인증 정보 → API 키. 무료 할당량은 하루 10,000 단위, 댓글 목록 요청 1회(최대 100개)가 1 단위.

### 자주 나는 오류
- `403 commentsDisabled`: 댓글이 꺼진 영상. 다른 영상을 고른다.
- `403 quotaExceeded`: 하루 할당량 초과. 다음 날 다시.
- 영어 댓글이 없으면 감성 줄은 비어 나온다. 영어가 많은 영상(K-pop 공식 MV 등)을 고른다.
