# Strategy vs buy and hold

5 symbols, each with its own $25,000 account, 2021-01-04 to 2026-11-25. Buy and hold uses Yahoo prices adjusted for splits and dividends. Strategy max drawdown is TradingView's intrabar figure. Exposure = average share of the account invested during regular hours.


## By symbol

```
                     return_%  CAGR_%  max_DD_%  return/maxDD  exposure_%
symbol version                                                           
AMD    buy and hold    340.81   28.65    -65.45          5.21      100.00
       v1 (10% cap)      2.89    0.48     -1.19          2.43        0.34
       v2 (10% cap)      2.85    0.48     -0.88          3.24        0.23
       v2 (50% cap)     12.72    2.05     -4.39          2.90        1.15
AMZN   buy and hold     49.50    7.07    -56.15          0.88      100.00
       v1 (10% cap)     -0.75   -0.13     -1.51         -0.50        0.10
       v2 (10% cap)     -0.43   -0.07     -1.26         -0.34        0.06
       v2 (50% cap)     -1.68   -0.29     -5.43         -0.31        0.29
META   buy and hold    124.08   14.68    -76.74          1.62      100.00
       v1 (10% cap)     -2.28   -0.39     -2.45         -0.93        0.10
       v2 (10% cap)     -1.28   -0.22     -1.46         -0.88        0.07
       v2 (50% cap)     -7.59   -1.33     -8.76         -0.87        0.35
NVDA   buy and hold   1045.20   51.29    -66.34         15.76      100.00
       v1 (10% cap)     -1.28   -0.22     -2.54         -0.50        0.25
       v2 (10% cap)     -0.58   -0.10     -1.48         -0.39        0.14
       v2 (50% cap)     -3.47   -0.60     -7.14         -0.49        0.67
TSLA   buy and hold     58.51    8.14    -73.63          0.79      100.00
       v1 (10% cap)      0.24    0.04     -1.60          0.15        0.26
       v2 (10% cap)      1.06    0.18     -0.82          1.29        0.14
       v2 (50% cap)      4.09    0.68     -4.13          0.99        0.67
```

## Equal-weight average of the symbols

```
              return_%  CAGR_%  exposure_%  portfolio_max_DD_% (daily)
version                                                               
buy and hold    323.62   21.96      100.00                      -61.69
v1 (10% cap)     -0.24   -0.04        0.21                       -0.81
v2 (10% cap)      0.32    0.05        0.13                       -0.38
v2 (50% cap)      0.81    0.10        0.63                       -2.18
```

## Average return by year (%)

```
version  buy and hold  v1 (10% cap)  v2 (10% cap)  v2 (50% cap)
year                                                           
2021            50.42         -0.28         -0.19         -0.94
2022           -56.82         -0.01          0.49          1.93
2023           148.67         -0.05          0.03          0.26
2024            65.23          0.08          0.07          0.09
2025            29.18         -0.10         -0.25         -1.41
2026            10.58          0.11          0.17          0.81
```
