# ch09_seed_bundle — 9장 실습: 씨앗 3개 → 후보 → 양수 주 비율 판정 → 뭉치 계열

```bash
cd ch09_seed_bundle
python ch09_seed_bundle.py --pull --exclude "walmart near me" "kimchi jjigae near me"   # 관련 검색어 + 혼자 받기 + 분석
python ch09_seed_bundle.py --drop-last 2        # 받아 둔 data/ 로 분석만 (최근 2주 잠정값 제외)
python ch09_seed_bundle.py --manual             # gt_csv/<후보>.csv (구글 트렌드 화면에서 받은 CSV) 로 분석
```
출력: `data/related_YYYYMMDD.csv`, `data/single_YYYYMMDD.csv`, `data/judgement.csv`, `data/bundle.csv`, `data/bundle_chart.png`.
