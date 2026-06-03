---
name: xauusd-trading-system
description: "XAUUSD B+T quantitative trading system — dual timeframe (M5 + M1), 24h"
metadata: 
  node_type: memory
  type: project
  originSessionId: 0122a8fc-45b7-4c5c-bf59-190bcf0c4937
---

# XAUUSD 量化交易系统

## 项目路径
- E:\product\trade

## 账户
- Demo: 60071679 @ TMGM (余额 ~$896)
- 实盘: 50254146 @ TradeMaxGlobal-Live (勿用!)

## 策略: B+T 双模型
| 模型 | 逻辑 | M5参数 | M1参数 |
|------|------|:------:|:------:|
| B 动量回调 | 动量K线≥ATR → 回调到实体50%+ → EMA排列确认 → 入场 | SL=$7.50 | SL=$7.50 |
| T 趋势延续 | ADX>阈值 → 回调到EMA10/20区域 → 影线反转确认 → 入场 | ADX>25 Wick>1.2 | ADX>20 Wick>0.8 |

## 共同参数
- 止损: $7.50 (硬封顶)
- 时间止损: 8根K线未盈利退出
- 移动止盈: 0.5R保本 → 1R激活0.5R追踪 → 1.5R收紧0.3R → 2R→0.2R → 3R锁死
- 交易时间: **24小时全天候** (2026-06-04起放开)
- 风控: 5连亏冷却30min, 再5连亏全天锁死, 最多30单/天, 仅1单持仓

## 回测验证汇总

### M5（原版）
- 15.5个月 (2025-02 ~ 2026-06): 3,891笔, 76%WR, +$3,695, 17/17月盈利

### M1 24h（新版）
- 3.5个月 (2026-02-20 ~ 2026-06-03): 7,372笔, 76%WR, +$5,128, 5/5月盈利
- 22天对比: 24h +$1,325 vs 限时 +$843

## 模块结构
```
core/
├── strategy_b_m5.py    # M5 B模型
├── strategy_t_m5.py    # M5 T模型
├── strategy_b_m1.py    # M1 B模型
├── strategy_t_m1.py    # M1 T模型
```
