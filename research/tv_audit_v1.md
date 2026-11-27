# 交易稽核：TradingView v1（5 檔，2021–2026，510 個部位）

由 `python -m daytrader.tv_diagnose research/tv_exports` 產生。每個部位都加上進場前就知道的資訊（Yahoo 日線、歷史財報日）。

510 positions from 5 symbols.


## overall

```
     positions  win_%    PF   net_$  avg_$
all      510.0  46.47  0.96 -298.96  -0.59
```

## setup

```
       positions   win_%    PF   net_$  avg_$
setup                                        
L1          14.0   50.00  1.01    2.18   0.16
L2         141.0   45.39  0.98  -31.18  -0.22
S1           5.0  100.00   inf  319.37  63.87
S2         271.0   45.76  0.94 -187.36  -0.69
S3          79.0   46.84  0.80 -401.97  -5.09
```

## ADR(20) of the stock

```
          positions  win_%    PF   net_$  avg_$
adr20                                          
<2.5%          35.0  51.43  0.68 -128.80  -3.68
2.5-3.5%      112.0  53.57  1.39  469.46   4.19
3.5-4.5%      162.0  40.12  0.83 -406.32  -2.51
>=4.5%        201.0  46.77  0.92 -233.30  -1.16
```

## earnings day (catalyst) by side

```
                    positions  win_%    PF   net_$  avg_$
side  earnings_day                                       
long  False             124.0  45.97  1.08   99.55   0.80
      True               31.0  45.16  0.71 -128.55  -4.15
short False             285.0  45.61  0.94 -238.83  -0.84
      True               70.0  51.43  0.97  -31.13  -0.44
```

## earnings day by setup

```
                    positions   win_%    PF   net_$  avg_$
setup earnings_day                                        
L1    False               7.0   71.43  4.56  143.93  20.56
      True                7.0   28.57  0.27 -141.75 -20.25
L2    False             117.0   44.44  0.96  -44.38  -0.38
      True               24.0   50.00  1.05   13.20   0.55
S1    False               5.0  100.00   inf  319.37  63.87
S2    False             219.0   45.21  0.90 -260.87  -1.19
      True               52.0   48.08  1.12   73.51   1.41
S3    False              61.0   42.62  0.79 -297.33  -4.87
      True               18.0   61.11  0.83 -104.64  -5.81
```

## opening gap size (abs)

```
         positions  win_%    PF   net_$  avg_$
abs gap                                       
3-4%         215.0  46.05  0.98  -53.76  -0.25
4-6%         152.0  46.05  0.90 -240.99  -1.59
6-10%        104.0  47.12  1.04   56.11   0.54
>=10%         39.0  48.72  0.91  -60.32  -1.55
```

## gap breaks the 20-day range (longs: above high, shorts: below low)

```
               positions  win_%    PF   net_$  avg_$
breakaway gap                                       
False              362.0  48.07  1.00   -9.99  -0.03
True               148.0  42.57  0.85 -288.97  -1.95
```

## prior 5-day run (longs)

```
       positions  win_%    PF   net_$  avg_$
run5                                        
down        76.0  50.00  1.23  161.16   2.12
0-5%        26.0  50.00  1.03    4.37   0.17
5-15%       46.0  36.96  0.78 -145.29  -3.16
>15%         7.0  42.86  0.58  -49.24  -7.03
```

## prior 5-day run (shorts)

```
          positions  win_%    PF   net_$  avg_$
run5                                           
<-15%           5.0  40.00  0.66  -66.49 -13.30
-15..-5%       98.0  39.80  0.62 -759.14  -7.75
-5..0%         87.0  47.13  1.26  274.49   3.16
up            165.0  50.91  1.13  281.18   1.70
```

## SPY above 20-day average (prior close) by side

```
                       positions  win_%    PF   net_$  avg_$
side  spy_above_sma20                                       
long  False                 57.0  50.88  0.85  -93.10  -1.63
      True                  98.0  42.86  1.06   64.10   0.65
short False                184.0  41.85  0.80 -656.43  -3.57
      True                 171.0  52.05  1.18  386.47   2.26
```

## entry time (NY)

```
             positions  win_%    PF   net_$  avg_$
entry                                             
10:00-10:30      191.0  48.17  1.13  386.30   2.02
10:30-11:00       91.0  47.25  0.86 -191.10  -2.10
11:00-12:00       89.0  46.07  0.87 -160.69  -1.81
12:00-13:00       78.0  47.44  0.97  -21.05  -0.27
>=13:00           61.0  39.34  0.55 -312.42  -5.12
```

## symbol

```
        positions  win_%    PF   net_$  avg_$
symbol                                       
AMD         154.0  51.30  1.45  721.71   4.69
AMZN         50.0  44.00  0.76 -188.05  -3.76
META         61.0  32.79  0.46 -571.03  -9.36
NVDA        113.0  47.79  0.81 -321.23  -2.84
TSLA        132.0  46.97  1.03   59.64   0.45
```

## Excursions (per exit fill)

```
                                           0
fills                                 676.00
losers that were up >=1% first (%)     13.19
losers that were up >=0.5% first (%)   35.07
median MFE of losers %                  0.34
median MFE of winners %                 1.31
winners: median kept share of MFE       0.75
```
