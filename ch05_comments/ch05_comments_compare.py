"""5장 실습: 한 영상의 댓글을 인기순(relevance)과 최신순(time)으로 받아 비교한다.

사용법 (Codespaces 터미널):
    export YT_API_KEY=...            # 또는 Codespaces secret 으로 등록
    python scripts/ch05_comments_compare.py --video VIDEO_ID --n 500

출력: 표의 열 줄을 탭 구분으로 찍고, data/comments_<VIDEO_ID>.csv 와
      data/ch05_table_<VIDEO_ID>.csv 를 남긴다.
"""
import argparse, os, sys, datetime as dt
import pandas as pd
import re
from googleapiclient.errors import HttpError

def safe_error(e):
    """HttpError 에서 키가 든 주소를 빼고 상태와 이유만 돌려준다."""
    reason = ""
    try:
        reason = e.error_details[0].get("reason", "")
    except Exception:
        pass
    msg = re.sub(r"key=[^&\s]+", "key=***", str(e))
    msg = re.sub(r"https?://\S+", "<url>", msg)
    return f"API 오류 {e.resp.status} ({reason}): {msg[:200]}"

from googleapiclient.discovery import build
from langdetect import detect, DetectorFactory
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

DetectorFactory.seed = 0
REG = {"ko": "한국", "ja": "일본", "zh-cn": "중국", "zh-tw": "대만·홍콩", "en": "영어권", "es": "스페인어권",
       "pt": "브라질·포르투갈", "id": "인도네시아", "th": "태국", "vi": "베트남", "tl": "필리핀",
       "fr": "프랑스어권", "de": "독일어권", "ru": "러시아어권", "ar": "아랍어권", "tr": "튀르키예", "hi": "인도"}


#def fetch(yt, video_id, order, n):
#    rows, tok = [], None
#    while len(rows) < n:
#        r = yt.commentThreads().list(part="snippet", videoId=video_id, order=order, maxResults=100,
#                                     textFormat="plainText", pageToken=tok).execute()
#        for it in r["items"]:
def fetch(yt, video_id, order, n):
    rows, tok = [], None
    while len(rows) < n:
        try:
            r = yt.commentThreads().list(part="snippet", videoId=video_id, order=order, maxResults=100,
                                         textFormat="plainText", pageToken=tok).execute()
        except HttpError as e:
            hint = {"videoNotFound": "영상 ID가 틀렸습니다. watch?v= 뒤 11글자를 확인하세요.",
                    "commentsDisabled": "댓글이 꺼진 영상입니다. 다른 영상을 고르세요.",
                    "quotaExceeded": "오늘 할당량을 다 썼습니다. 내일 다시.",
                    "accessNotConfigured": "프로젝트에 YouTube Data API v3 가 사용 설정되지 않았습니다.",
                    "keyInvalid": "키가 잘못됐습니다. secret 값을 확인하세요."}
            reason = (e.error_details[0].get("reason", "") if e.error_details else "")
            sys.exit(safe_error(e) + "\n" + hint.get(reason, ""))
        for it in r["items"]:
#---------------------------
            s = it["snippet"]["topLevelComment"]["snippet"]
            rows.append(dict(order=order, id=it["id"], published=s["publishedAt"],
                             likes=s["likeCount"], text=s["textDisplay"]))
        tok = r.get("nextPageToken")
        if not tok:
            break
    return pd.DataFrame(rows[:n])


def lang_of(t):
    t = str(t).strip()
    if len(t) < 10:
        return "short"
    try:
        return detect(t)
    except Exception:
        return "unk"


def summarize(df, sia):
    df = df.copy()
    df["lang"] = df.text.map(lang_of)
    df["reg"] = df.lang.map(REG).fillna("기타·판정 안 함")
    en = df[df.lang == "en"].copy()

    def pol(t):
        c = sia.polarity_scores(str(t))["compound"]
        return "긍정" if c >= .05 else ("부정" if c <= -.05 else "중립")

    en["sent"] = en.text.map(pol) if len(en) else []
    w = en.groupby("sent")["likes"].sum() if len(en) else pd.Series(dtype=float)
    vals = [len(df), int(df.likes.median()) if len(df) else 0,
            f"{df.published.min()[:10]} ~ {df.published.max()[:10]}" if len(df) else "",
            round((df.lang == "en").mean() * 100, 1), round((df.lang == "ko").mean() * 100, 1),
            ", ".join(df.reg.value_counts().index[:3]),
            round((en.sent == "긍정").mean() * 100, 1) if len(en) else None,
            round((en.sent == "부정").mean() * 100, 1) if len(en) else None,
            round(w.get("긍정", 0) / max(w.sum(), 1) * 100, 1) if len(en) else None]
    return df, vals


def main():
    ap = argparse.ArgumentParser()
    #ap.add_argument("--video", required=True, help="유튜브 영상 ID (watch?v= 뒤 11글자)")
    #ap.add_argument("--n", type=int, default=500, help="정렬마다 받을 댓글 수")
    ap.add_argument("--video", default="aXhJcdXPyYI", help="유튜브 영상 ID (watch?v= 뒤 11글자)")
    ap.add_argument("--n", type=int, default=100, help="정렬마다 받을 댓글 수")
    #------------------
    ap.add_argument("--out", default="data")
    a = ap.parse_args()

    key = os.environ.get("YT_API_KEY")
    if not key:
        sys.exit("환경변수 YT_API_KEY 가 없습니다. export YT_API_KEY=... 또는 Codespaces secret 으로 등록하세요.")
    os.makedirs(a.out, exist_ok=True)
    yt = build("youtube", "v3", developerKey=key)
    sia = SentimentIntensityAnalyzer()

    top, new = fetch(yt, a.video, "relevance", a.n), fetch(yt, a.video, "time", a.n)
    top2, va = summarize(top, sia)
    new2, vb = summarize(new, sia)
    overlap = len(set(top.id) & set(new.id))

    labels = ["받은 댓글 수", "댓글 1개당 좋아요 중앙값", "작성일 범위(가장 오래된 것 ~ 최신)", "영어 비율 %",
              "한국어 비율 %", "상위 3개 언어권", "긍정 % (영어, VADER)", "부정 % (영어, VADER)", "긍정 % (좋아요 가중)"]
    rows = [(labels[0], va[0], vb[0]), ("두 묶음에 겹치는 댓글 수", overlap, overlap)] + list(zip(labels[1:], va[1:], vb[1:]))

    print(f"영상 ID: {a.video}   받은 날짜: {dt.date.today()}   정렬마다 {a.n}개")
    print("항목\t인기순(relevance)\t최신순(time)")
    for l, x, y in rows:
        print(f"{l}\t{x}\t{y}")

    pd.concat([top2, new2]).to_csv(f"{a.out}/comments_{a.video}.csv", index=False)
    pd.DataFrame(rows, columns=["항목", "인기순", "최신순"]).to_csv(f"{a.out}/ch05_table_{a.video}.csv", index=False)
    print(f"\n저장: {a.out}/comments_{a.video}.csv, {a.out}/ch05_table_{a.video}.csv")


if __name__ == "__main__":
    main()
