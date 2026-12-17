# 1장. 15개국 "Korean drama" 토픽과 검색 이용자 몫

실습 문서의 3단계 "파이썬으로 합쳐 그리기"다. 자료는 모두 코드가 원격에서 받는다. 두 그림이 나온다. 왼쪽은 15개국 토픽 계열의 12개월 이동평균, 오른쪽은 검색 이용자 몫(인터넷 이용률 × 구글 점유율).

## 실행

```bash
pip install -r ../requirements.txt     # 처음 한 번 (pytrends 포함)
cd ch01_long_history
python ch01_kdrama_15c.py              # 15개국 전부. 나라마다 8초씩 쉬어 가므로 3~5분
python ch01_kdrama_15c.py --countries US,IN,JP   # 몇 나라만 먼저
```

- 구글 트렌드: pytrends(비공식)로 나라별 토픽 `/m/0740gt`, 2004-현재 월간을 받아 `data/kdrama_XX.csv`로 저장한다. 이미 있는 나라는 건너뛰므로, 중간에 막혀도(429) 다시 실행하면 이어서 받는다.
- 세계은행 인터넷 이용률: API에서 바로 받는다. 막히면 `data/worldbank.csv`(API_IT.NET.USER.ZS)를 넣는다.
- StatCounter 구글 점유율: `data/statcounter_XX.csv`가 있으면 연도별 값, 없으면 스크립트의 2024년 고정값. 어느 나라가 고정값인지 화면에 찍힌다.
- 대만은 세계은행에 없다. 스크립트의 `TAIWAN_NET`에 TWNIC 연도별 값을 적는다.

결과: `data/ch01_kdrama_15c.png`, `data/gt_15c_monthly.csv`, `data/user_share_monthly.csv`. 그림을 저장소에 남기려면 `git add -f data/ch01_kdrama_15c.png`.

## 알아 둘 것

- pytrends는 구글의 비공식 통로라 어느 날 막힐 수 있다(책 둘째 마당의 "받는 네 가지 길" 가운데 둘째). 막히면 1단계처럼 화면에서 받은 `multiTimeline.csv`를 `data/kdrama_XX.csv`로 넣고 `--no-fetch`로 돌린다.
- 받은 날짜가 다르면 값이 조금 다르다(2장). CSV 안에 받은 날짜를 적어 두지 않으므로 파일의 수정 시각이 그 기록이다.
- 미국·일본처럼 2004년에 이미 이용률이 60%를 넘은 나라와 인도·인도네시아처럼 2%에서 시작한 나라를 견주는 것이 4단계의 질문이다.
