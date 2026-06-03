# XAUUSD 量化交易系统

## 架构

```
trade/
├── config/
│   ├── settings.py          # 全局配置参数
│   ├── sessions.py          # 交易时段管理
│   └── news_calendar.py     # 新闻日历过滤
├── core/
│   ├── mt5_connector.py     # MT5 行情 & 账户连接器
│   ├── regime_detector.py   # 市场状态识别 (ADX/ATR/BB)
│   ├── strategy_a.py        # 模型A: 压缩突破 (M5)
│   ├── strategy_b.py        # 模型B: 动量回调 (M1)
│   ├── strategy_c.py        # 模型C: RSI极端反转 (M1)
│   ├── risk_manager.py      # 风控状态机
│   ├── trailing_stop.py     # 移动止盈梯子
│   ├── order_executor.py    # MT5 订单执行
│   └── logger.py            # 日志模块
├── data/
│   ├── database.py          # SQLite 数据库 (6张表)
│   └── cloud_sync.py        # 云数据库同步
├── logs/                    # 运行日志
├── main.py                  # 主交易循环（支持 --dry-run 模拟）
├── check_env.py             # 环境检查
├── review_today.py          # 每日复盘脚本
├── start.bat                # Windows 一键启动
├── requirements.txt
└── README.md
```

## 快速启动

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 检查环境
python check_env.py

# 3. 模拟运行（用模拟数据测试信号，不下单）
python main.py --dry-run

# 4. 确认无误后，单次扫描（连接MT5但不自动交易）
python main.py --once --dry-run

# 5. 实盘（MT5已登录 + 确认风控参数后）
python main.py

# 或者直接双击 start.bat
```

> `--dry-run` 模式在没有MT5时自动使用模拟行情数据，可以测试策略信号逻辑。

## 核心设计

**状态驱动策略分配** — 不是按时间硬切策略，而是根据实时市场状态动态调整：

| 市场状态 | 判定 | 策略权重 (A/B/C) |
|----------|------|:----:|
| 强上涨 | ADX>25, EMA多头 | 30/60/10 |
| 强下跌 | ADX>25, EMA空头 | 30/60/10 |
| 压缩积蓄 | BB带宽比<0.55 | 80/10/10 |
| 震荡无序 | ADX<20, EMA交织 | 10/20/70 |
| 高波动 | ATR比>1.5 | 50/30/20 |

时段仅做±15%的权重微调。

**移动止盈梯子** — 无固定TP，浮盈越大追踪越紧。

**风控熔断** — 5连亏暂停30分钟，再次5连亏全天锁死。

## 账户

- TMGM Demo #60100684
- 服务器: trademaxglobal-demo
- 0.01 lot / 1000x杠杆
