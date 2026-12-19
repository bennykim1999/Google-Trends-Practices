# ch11_same_ruler — 11장 실습: 여러 나라를 같은 자로 재기

```bash
cd ch11_same_ruler
python ch11_same_ruler.py --pull            # BR, US, JP: 관련 검색어 + 혼자 받기 + 판정 + 공시표 (15분쯤)
python ch11_same_ruler.py --pull --geo JP   # 한 나라만
python ch11_same_ruler.py --drop-last 2     # 받아 둔 data/ 로 분석만
```
감수: 첫 분석 뒤 생기는 `review/<GEO>_template.csv` 를 감수자마다 채워 `review/<GEO>.csv`(열: 후보, 감수자, 판정 OK/NOT OK, 이유)로 합치면 다수결·일치율·κ 가 공시표에 들어간다.
출력: `data/<GEO>_related.csv`, `<GEO>_single.csv`, `<GEO>_judgement.csv`, `data/disclosure.csv`.
