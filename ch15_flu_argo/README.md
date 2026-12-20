# ch15_flu_argo — 15장 실습: 독감 트렌드가 실패한 자리에서 ARGO가 바꾼 세 가지

```bash
cd ch15_flu_argo
pip install scikit-learn statsmodels      # 처음 한 번
python ch15_flu_argo.py --pull            # CDC ILINet(Delphi Epidata API, 키 없음) + 검색어 18개를 하나씩 혼자, 3분쯤
python ch15_flu_argo.py                   # 독감 현재 예측
```

미국 2014-10~2019-09 주별. 2016-10부터 156주를 매주 '지난주까지의 자료로 이번 주'로 맞힌다.
모형 다섯: 단순(지난 값) / 공식만(AR: t-1, t-2, t-3, t-52) / 검색만·고정(독감 트렌드식: 첫 2년에 한 번 맞추고 그대로) /
검색만·매주 다시(LASSO, 2년 창) / 공식+검색(ARGO식: AR + 검색, LASSO, 2년 창, 매주 다시)
나오는 것: 표본 밖 RMSE·MAE·상관·과대추정 주, 철마다 RMSE, 봉우리 주와 값, ARGO식이 매주 고른 말의 비율('flu shot' 같은 접종 홍보 말을 떨어뜨리는가)


옵션: `--window 104`(재적합 창, 주) `--test-start 2016-10-01` `--lag 1`(공식 자료 지연, 주. 2로 바꾸면 더 엄격)
저장: `data/ili_us.csv`, `data/searchA_US_<날짜>.csv`, `data/p15a_predictions.csv`, `data/p15a_selected.csv`, `data/fig_ch15.png`
