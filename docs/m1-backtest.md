---
name: m1-backtest
description: "M1 B+T model — 24h, ADX≥15, Wick≥0.5, 0.1 lots"
metadata: 
  node_type: memory
  type: project
  originSessionId: 0122a8fc-45b7-4c5c-bf59-190bcf0c4937
---

# M1 级别回测（24小时全天候）

## 最终参数（三轮优化）
| 参数 | V1 | V2 | **V3(最终)** |
|------|:--:|:--:|:--:|
| SL | $7.50 | $7.50 | **$7.50** |
| ADX | 20 | 20 | **15** |
| Wick | 0.8 | 0.8 | **0.5** |
| 交易时间 | 限时 | 24h | **24h** |

- V1: 27组合穷举 (3 SL × 3 ADX × 3 Wick)
- V2: 去掉凌晨过滤，24h回测
- V3: 扩大搜索范围，ADX 15-20, Wick 0.5-0.8

## V3 优化结果（15天窗口）
| ADX | Wick | 笔数 | 总盈利 | PF | 最差日 |
|-----|------|:---:|:-----:|:--:|:-----:|
| 20 | 0.8 | 1109 | +$664 | 2.23 | +$24 |
| **15** | **0.5** | **1326** | **+$919** | **2.49** | **+$37** |

交易量+20%，利润+38%，PF 2.49，全部盈利日。

## 3.5个月回测（2026-02-20 ~ 2026-06-03，旧参数）
| 月份 | 笔数 | 胜率 | 月盈亏 | 累计 |
|------|:---:|:---:|:-----:|:-----:|
| 2-6月 | 7,372 | 76% | +$5,128 | PF=1.91 | 5/5月 |

## Git 远程
- ubuntu@129.211.14.200:~/git/trade.git

## 脚本位置
- E:\product\trade\core\strategy_b_m1.py
- E:\product\trade\core\strategy_t_m1.py
- E:\product\trade\backtest_m1.py
- E:\product\trade\main.py
