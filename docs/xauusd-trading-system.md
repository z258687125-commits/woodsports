---
name: xauusd-trading-system
description: "XAUUSD B+T — M1 24h, 0.1 lots, ADX≥15, Wick≥0.5, SL=$7.50"
metadata: 
  node_type: memory
  type: project
  originSessionId: 0122a8fc-45b7-4c5c-bf59-190bcf0c4937
---

# XAUUSD 量化交易系统

## 项目
- 路径: E:\product\trade
- Git: ubuntu@129.211.14.200:~/git/trade.git

## 账户
- Demo: 60071679 @ TradeMaxGlobal-Demo (余额 ~$896)
- 实盘: 50254146 @ TradeMaxGlobal-Live (勿用!)

## 策略: B+T M1 24h
| 模型 | 逻辑 | 参数 |
|------|------|------|
| B 动量回调 | 动量K线≥ATR → 回调50%+ → EMA确认 | SL=$7.50 |
| T 趋势延续 | ADX≥15 → EMA回调 → Wick≥0.5确认 | ADX>15, Wick>0.5 |

## 参数
- 手数: 0.10
- 止损: $7.50
- 时间止损: 8根M1
- 移动止盈: 0.5R保本 → 1R/0.5R → 1.5R/0.3R → 2R/0.2R → 3R/0.1R
- 交易时间: 24h
- 风控: 5连亏冷却30min, 再5连亏锁死, ≤30单/天, 单持仓

## 启动
```cmd
cd /d E:\product\trade
C:\Users\叉子\AppData\Local\Python\pythoncore-3.14-64\python.exe main.py
```

## 复盘
```cmd
C:\Users\叉子\AppData\Local\Python\pythoncore-3.14-64\python.exe E:\product\trade\review_today.py
```

## 跨电脑克隆
```cmd
git clone ubuntu@129.211.14.200:~/git/trade.git
```
