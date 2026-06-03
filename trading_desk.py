"""
XAUUSD 交易管理桌面软件
集成: 实时行情 / 策略可视化 / 一键交易 / 交易记录 / 每日总结
"""

import sys
import os
import json
import time
import threading
from datetime import datetime
from typing import Optional, Dict, List

# --- Tkinter ---
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext

# --- Project modules ---
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pytz
import pandas as pd
import numpy as np

from config.settings import (
    MT5_SYMBOL, VOLUME, MAX_RISK_R,
    ADX_TREND_THRESHOLD, ATR_HIGH_VOL_RATIO, BB_COMPRESSION_RATIO,
)
from data.database import db
from core.trading_engine import TradingEngine

BJT = pytz.timezone("Asia/Shanghai")

# ---------------------------------------------------------------------------
# 颜色 & 样式
# ---------------------------------------------------------------------------
BG = "#1a1a2e"
BG2 = "#16213e"
BG3 = "#0f3460"
FG = "#e0e0e0"
ACCENT = "#e94560"
GREEN = "#00c853"
RED = "#ff1744"
YELLOW = "#ffd600"
BLUE = "#448aff"
FONT = ("Microsoft YaHei", 10)
FONT_SM = ("Microsoft YaHei", 9)
FONT_H1 = ("Microsoft YaHei", 16, "bold")
FONT_H2 = ("Microsoft YaHei", 12, "bold")
FONT_MONO = ("Consolas", 10)

# 市场状态中文
REGIME_CN = {
    "TRENDING_UP": "上涨趋势",
    "TRENDING_DOWN": "下跌趋势",
    "COMPRESSION": "压缩蓄力",
    "RANGING": "震荡盘整",
    "HIGH_VOLATILITY": "高波动",
    "UNKNOWN": "未知",
}


def style_widgets():
    style = ttk.Style()
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=FG, fieldbackground=BG2)
    style.configure("TNotebook", background=BG, borderwidth=0)
    style.configure("TNotebook.Tab", background=BG2, foreground=FG, padding=[15, 5], font=FONT)
    style.map("TNotebook.Tab", background=[("selected", BG3)], foreground=[("selected", "white")])
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=FG, font=FONT)
    style.configure("TButton", background=BG3, foreground="white", font=FONT, borderwidth=0, padding=[10, 5])
    style.map("TButton", background=[("active", ACCENT)])
    style.configure("Treeview", background=BG2, foreground=FG, fieldbackground=BG2, font=FONT_SM, rowheight=24)
    style.configure("Treeview.Heading", background=BG3, foreground="white", font=FONT_SM)
    style.configure("TLabelframe", background=BG, foreground=FG)
    style.configure("TLabelframe.Label", background=BG, foreground=ACCENT, font=FONT_H2)


# ===========================================================================
# 后台数据线程
# ===========================================================================
class DataThread:
    """后台线程：连接MT5，轮询行情和持仓"""

    def __init__(self):
        self.running = False
        self.thread: Optional[threading.Thread] = None
        self.lock = threading.Lock()

        self.bid = 0.0
        self.ask = 0.0
        self.spread = 0.0
        self.regime = "UNKNOWN"
        self.regime_details: Dict = {}
        self.positions: List[Dict] = []
        self.balance = 0.0
        self.equity = 0.0
        self.symbol_mode = None  # 0=正常交易, 非0=限制/休市
        self.connected = False
        self.last_update = ""

    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False

    def _loop(self):
        import MetaTrader5 as mt5
        if not mt5.initialize():
            return
        self.connected = True

        tick_cnt = 0
        while self.running:
            try:
                tick_cnt += 1

                tick = mt5.symbol_info_tick(MT5_SYMBOL)
                if tick:
                    with self.lock:
                        self.bid = tick.bid
                        self.ask = tick.ask
                        self.spread = tick.ask - tick.bid

                acc = mt5.account_info()
                if acc:
                    with self.lock:
                        self.balance = acc.balance
                        self.equity = acc.equity

                positions = mt5.positions_get(symbol=MT5_SYMBOL)
                pos_list = []
                if positions:
                    for p in positions:
                        pos_list.append({
                            "ticket": p.ticket,
                            "type": "做多" if p.type == 0 else "做空",
                            "volume": p.volume,
                            "open_price": p.price_open,
                            "current_price": p.price_current,
                            "sl": p.sl,
                            "tp": p.tp,
                            "profit": p.profit,
                            "comment": p.comment,
                        })
                with self.lock:
                    self.positions = pos_list

                # 品种交易模式：每10秒查一次
                if tick_cnt % 10 == 0:
                    try:
                        info = mt5.symbol_info(MT5_SYMBOL)
                        if info:
                            with self.lock:
                                self.symbol_mode = info.trade_mode
                    except Exception:
                        pass

                # 市场状态：仅在M5 K线闭合瞬间重新计算（每5分钟）
                is_m5_close = (datetime.now(BJT).minute % 5 == 0 and datetime.now(BJT).second <= 2)
                if is_m5_close:
                    try:
                        from core.regime_detector import detect_regime
                        rates = mt5.copy_rates_from_pos(MT5_SYMBOL, mt5.TIMEFRAME_M5, 0, 200)
                        if rates is not None and len(rates) >= 50:
                            df = pd.DataFrame(rates)
                            df['time'] = pd.to_datetime(df['time'], unit='s')
                            df.set_index('time', inplace=True)
                            regime, details = detect_regime(df)
                            with self.lock:
                                self.regime = regime.value
                                self.regime_details = details
                    except Exception:
                        pass

                with self.lock:
                    self.last_update = datetime.now(BJT).strftime("%H:%M:%S")

            except Exception:
                pass

            time.sleep(1)

        mt5.shutdown()
        self.connected = False


# ===========================================================================
# 主程序
# ===========================================================================
class TradingDesk:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("XAUUSD 交易管理台 — M1 B+T 策略")
        self.root.geometry("1280x820")
        self.root.configure(bg=BG)
        style_widgets()

        self.data = DataThread()
        self.data.start()

        self.engine = TradingEngine()
        self.engine.set_callbacks(log=self._log, state=self._on_engine_state)

        self._build_ui()
        self._refresh_loop()

    def _build_ui(self):
        # 顶部标题栏
        title_frame = tk.Frame(self.root, bg=BG3, height=50)
        title_frame.pack(fill="x")
        tk.Label(title_frame, text="XAUUSD 交易管理台",
                 font=FONT_H1, bg=BG3, fg="white").pack(side="left", padx=20, pady=8)
        self.clock_lbl = tk.Label(title_frame, text="", font=FONT_MONO, bg=BG3, fg=YELLOW)
        self.clock_lbl.pack(side="right", padx=20, pady=8)
        self.scan_lbl = tk.Label(title_frame, text="", font=FONT_SM, bg=BG3, fg=GREEN)
        self.scan_lbl.pack(side="right", padx=10, pady=8)

        # 状态栏
        self.status_var = tk.StringVar(value="正在连接...")
        status_bar = tk.Label(self.root, textvariable=self.status_var, bg=BG2, fg=FG,
                              font=FONT_SM, anchor="w", height=1)
        status_bar.pack(fill="x", side="bottom")

        # 标签页
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=5, pady=5)

        self.tab_dashboard = tk.Frame(notebook, bg=BG)
        self.tab_strategies = tk.Frame(notebook, bg=BG)
        self.tab_history = tk.Frame(notebook, bg=BG)
        self.tab_summary = tk.Frame(notebook, bg=BG)

        notebook.add(self.tab_dashboard, text="  实时行情  ")
        notebook.add(self.tab_strategies, text="  策略管理  ")
        notebook.add(self.tab_history, text="  交易记录  ")
        notebook.add(self.tab_summary, text="  每日总结  ")

        self._build_dashboard()
        self._build_strategies()
        self._build_history()
        self._build_summary()

    # ------------------------------------------------------------------
    # 实时行情面板
    # ------------------------------------------------------------------
    def _build_dashboard(self):
        # 顶部数据卡片
        row1 = tk.Frame(self.tab_dashboard, bg=BG)
        row1.pack(fill="x", padx=10, pady=5)

        # 信号灯
        light_card = tk.Frame(row1, bg=BG2, width=100, height=90)
        light_card.pack(side="left", padx=4)
        light_card.pack_propagate(False)
        tk.Label(light_card, text="信号灯", font=FONT_SM, bg=BG2, fg=FG).pack(pady=(8, 0))
        self.signal_light = tk.Canvas(light_card, width=30, height=30, bg=BG2, highlightthickness=0)
        self.signal_light.pack(pady=5)
        self._light_dot = self.signal_light.create_oval(5, 5, 28, 28, fill="#555555", outline="")

        cards = [
            ("引擎状态", "engine_val", GREEN),
            ("卖价 Bid", "bid_val", FG),
            ("买价 Ask", "ask_val", RED),
            ("点差", "spread_val", YELLOW),
            ("市场状态", "regime_val", BLUE),
            ("净值", "equity_val", FG),
        ]
        for title, varname, color in cards:
            card = tk.Frame(row1, bg=BG2, width=180, height=90)
            card.pack(side="left", padx=4, fill="both", expand=True)
            card.pack_propagate(False)
            tk.Label(card, text=title, font=FONT_SM, bg=BG2, fg=FG).pack(pady=(8, 0))
            lbl = tk.Label(card, text="---", font=("Consolas", 16, "bold"), bg=BG2, fg=color)
            lbl.pack()
            setattr(self, varname, lbl)

        # 中间区域
        row2 = tk.Frame(self.tab_dashboard, bg=BG)
        row2.pack(fill="both", expand=True, padx=10, pady=5)

        # 左：市场状态详情
        left = tk.LabelFrame(row2, text=" 市场状态详情 ", bg=BG2)
        left.pack(side="left", fill="both", expand=True, padx=(0, 5))
        self.regime_text = scrolledtext.ScrolledText(left, height=10, font=("Consolas", 9),
            bg=BG2, fg=FG, wrap="word", borderwidth=0)
        self.regime_text.pack(fill="both", expand=True, padx=5, pady=5)

        # 右：当前持仓
        right = tk.LabelFrame(row2, text=" 当前持仓 ", bg=BG2)
        right.pack(side="right", fill="both", expand=True, padx=(5, 0))
        self.pos_tree = ttk.Treeview(right, columns=(
            "ticket", "type", "volume", "entry", "current", "sl", "profit"),
            show="headings", height=5)
        pos_cols = [
            ("ticket", 80, "单号"), ("type", 55, "方向"), ("volume", 50, "手数"),
            ("entry", 85, "入场价"), ("current", 85, "当前价"), ("sl", 80, "止损"),
            ("profit", 85, "盈亏"),
        ]
        for col, w, txt in pos_cols:
            self.pos_tree.heading(col, text=txt)
            self.pos_tree.column(col, width=w, anchor="center")
        self.pos_tree.pack(fill="both", expand=True, padx=5, pady=5)

        # 底部：活动日志
        bottom = tk.LabelFrame(self.tab_dashboard, text=" 活动日志 ", bg=BG2)
        bottom.pack(fill="both", expand=True, padx=10, pady=5)
        self.log_text = scrolledtext.ScrolledText(bottom, height=6, font=("Consolas", 9),
            bg=BG2, fg=FG, wrap="word", borderwidth=0)
        self.log_text.pack(fill="both", expand=True, padx=5, pady=5)

    # ------------------------------------------------------------------
    # 策略管理面板
    # ------------------------------------------------------------------
    def _build_strategies(self):
        top = tk.Frame(self.tab_strategies, bg=BG)
        top.pack(fill="x", padx=10, pady=10)

        # 模型B
        card_b = tk.LabelFrame(top, text=" 模型 B — 动量回调 (M1) ", bg=BG2)
        card_b.pack(side="left", fill="both", expand=True, padx=5)

        info_b = [
            ("策略逻辑", "动量K线爆发(实体>=ATR) → 回调至实体50%以上 → EMA趋势确认 → 入场"),
            ("止损", f"${MAX_RISK_R:.2f}"), ("时间止损", "8根K线"),
            ("ADX筛选", f"> {ADX_TREND_THRESHOLD}"), ("最小置信度", "≥ 0.50"),
            ("回测(M1,30天)", "2,669笔 | 78%胜率 | +$1,775 | 盈亏比2.26"),
            ("回测(M1,6个月)", "7,372笔 | 76%胜率 | +$5,128 | 盈亏比1.91"),
        ]
        for k, v in info_b:
            tk.Label(card_b, text=f"  {k}：{v}", font=FONT_SM, bg=BG2, fg=FG,
                     anchor="w", justify="left").pack(fill="x", padx=10, pady=2)

        # 模型T
        card_t = tk.LabelFrame(top, text=" 模型 T — 趋势延续 (M1) ", bg=BG2)
        card_t.pack(side="right", fill="both", expand=True, padx=5)

        info_t = [
            ("策略逻辑", "ADX>15强趋势 → 回调至EMA10/20区间 → 影线反转确认 → 入场"),
            ("止损", f"${MAX_RISK_R:.2f}"), ("时间止损", "8根K线"),
            ("ADX阈值", "15 (M1优化)"), ("影线比例", "≥ 0.5"),
            ("最小置信度", "≥ 0.50"),
            ("回测(M1,30天)", "2,669笔 | 78%胜率 | +$1,775 | 盈亏比2.26"),
            ("回测(M1,6个月)", "7,372笔 | 76%胜率 | +$5,128 | 盈亏比1.91"),
        ]
        for k, v in info_t:
            tk.Label(card_t, text=f"  {k}：{v}", font=FONT_SM, bg=BG2, fg=FG,
                     anchor="w", justify="left").pack(fill="x", padx=10, pady=2)

        # 引擎控制按钮
        btn_frame = tk.Frame(self.tab_strategies, bg=BG)
        btn_frame.pack(pady=15)
        self.engine_btn = tk.Button(btn_frame, text="▶ 启动 B+T 自动交易",
                  bg=GREEN, fg="white", font=("Microsoft YaHei", 14, "bold"),
                  width=40, height=2,
                  command=self._toggle_engine)
        self.engine_btn.pack()

        # 快捷操作
        bottom = tk.LabelFrame(self.tab_strategies, text=" 快捷操作 ", bg=BG2)
        bottom.pack(fill="x", padx=10, pady=10)

        btn_frame = tk.Frame(bottom, bg=BG2)
        btn_frame.pack(pady=10)
        tk.Button(btn_frame, text="做多 0.1手", bg=GREEN, fg="white",
                  font=FONT, command=self._quick_long).pack(side="left", padx=10)
        tk.Button(btn_frame, text="做空 0.1手", bg=RED, fg="white",
                  font=FONT, command=self._quick_short).pack(side="left", padx=10)
        tk.Button(btn_frame, text="一键平仓", bg=ACCENT, fg="white",
                  font=FONT, command=self._close_all).pack(side="left", padx=10)

    # ------------------------------------------------------------------
    # 交易记录面板
    # ------------------------------------------------------------------
    def _build_history(self):
        toolbar = tk.Frame(self.tab_history, bg=BG2)
        toolbar.pack(fill="x", padx=10, pady=5)
        tk.Label(toolbar, text="交易记录", font=FONT_H2, bg=BG2, fg=ACCENT).pack(side="left", padx=10)
        tk.Button(toolbar, text="刷新", command=self._load_history, bg=BG3, fg="white").pack(side="right", padx=10)

        columns = ("id", "time", "ticket", "dir", "model", "regime", "entry", "exit", "pnl", "reason")
        self.hist_tree = ttk.Treeview(self.tab_history, columns=columns,
                                      show="headings", height=20)
        hist_cols = [
            ("id", 40, "#"), ("time", 145, "入场时间"), ("ticket", 75, "单号"),
            ("dir", 50, "方向"), ("model", 40, "模型"), ("regime", 95, "市场状态"),
            ("entry", 75, "入场价"), ("exit", 75, "出场价"),
            ("pnl", 75, "盈亏"), ("reason", 75, "离场原因"),
        ]
        for col, w, txt in hist_cols:
            self.hist_tree.heading(col, text=txt)
            self.hist_tree.column(col, width=w, anchor="center")
        self.hist_tree.pack(fill="both", expand=True, padx=10, pady=5)

        sb = ttk.Scrollbar(self.tab_history, orient="vertical", command=self.hist_tree.yview)
        self.hist_tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")

        self._load_history()

    # ------------------------------------------------------------------
    # 每日总结面板
    # ------------------------------------------------------------------
    def _build_summary(self):
        toolbar = tk.Frame(self.tab_summary, bg=BG2)
        toolbar.pack(fill="x", padx=10, pady=5)
        tk.Label(toolbar, text="每日总结", font=FONT_H2, bg=BG2, fg=ACCENT).pack(side="left", padx=10)
        tk.Button(toolbar, text="刷新", command=self._load_summary, bg=BG3, fg="white").pack(side="right", padx=10)
        tk.Button(toolbar, text="保存为文件",
                  command=self._save_summary_txt, bg=GREEN, fg="white").pack(side="right", padx=5)

        self.summary_text = scrolledtext.ScrolledText(self.tab_summary, font=("Consolas", 10),
            bg=BG2, fg=FG, wrap="word", borderwidth=0)
        self.summary_text.pack(fill="both", expand=True, padx=10, pady=5)

        self._load_summary()

    # ------------------------------------------------------------------
    # 刷新循环
    # ------------------------------------------------------------------
    def _refresh_loop(self):
        try:
            self._update_dashboard()
            self.clock_lbl.config(text=datetime.now(BJT).strftime("%Y-%m-%d %H:%M:%S"))
            # 下次扫描倒计时
            sec = datetime.now(BJT).second
            remaining = 60 - sec
            if self.engine.running:
                self.scan_lbl.config(text=f"下次扫描: {remaining}秒后", fg=GREEN)
            else:
                self.scan_lbl.config(text=f"扫描: 未启动 | 0.5s守护", fg=GREEN)
            if self.data.connected:
                self.status_var.set(f"已连接 | 更新时间: {self.data.last_update}")
            else:
                self.status_var.set("MT5 未连接 — 请先打开 MT5 终端")
        except Exception:
            pass
        self.root.after(500, self._refresh_loop)

    def _update_dashboard(self):
        with self.data.lock:
            bid = self.data.bid
            ask = self.data.ask
            spread = self.data.spread
            regime = self.data.regime
            details = self.data.regime_details.copy()
            positions = list(self.data.positions)
            balance = self.data.balance
            equity = self.data.equity

        self.bid_val.config(text=f"${bid:.2f}" if bid else "---")
        self.ask_val.config(text=f"${ask:.2f}" if ask else "---")
        self.spread_val.config(text=f"{spread:.2f}" if spread else "---")
        # 信号灯
        symbol_mode = self.data.symbol_mode
        # trade_mode: 0=FULL 1=CLOSE_ONLY 2=DISABLED(休市)
        if not self.data.connected:
            light_color = "#ffaa00"  # 黄 — 无法连接
            engine_text = "无连接"
        elif symbol_mode in (1, 2):
            light_color = "#ffaa00"  # 黄 — 休市/仅平仓
            engine_text = "休市" if symbol_mode == 2 else "仅平仓"
        elif self.engine.running:
            light_color = "#00ff55"  # 绿
            engine_text = "运行中"
        else:
            light_color = "#ff3333"  # 红
            engine_text = "已停止"
        self.signal_light.itemconfig(self._light_dot, fill=light_color)
        self.engine_val.config(text=engine_text, fg=light_color)
        self.regime_val.config(text=REGIME_CN.get(regime, regime))
        self.equity_val.config(text=f"${equity:.2f}")

        self.regime_text.delete(1.0, tk.END)
        if details:
            lines = []
            lines.append(f"  市场状态：{REGIME_CN.get(regime, regime)}")
            lines.append(f"  收盘价：  {details.get('close', '?')}")
            lines.append(f"  ADX：     {details.get('adx', '?')}")
            lines.append(f"  ATR(14)： {details.get('atr_short', '?')}")
            lines.append(f"  ATR(50)： {details.get('atr_long', '?')}")
            lines.append(f"  ATR比值： {details.get('atr_ratio', '?')}")
            lines.append(f"  BB带宽：  {details.get('bb_bandwidth', '?')}")
            lines.append(f"  BB宽带比：{details.get('bb_ratio', '?')}")
            lines.append(f"  EMA快线： {details.get('ema_fast', '?')}")
            lines.append(f"  EMA中线： {details.get('ema_medium', '?')}")
            lines.append(f"  EMA慢线： {details.get('ema_slow', '?')}")
            lines.append(f"  快线斜率：{details.get('ema_fast_slope', '?')}")
            lines.append(f"  判定依据：{details.get('regime_reason', '?')}")
            self.regime_text.insert(tk.END, "\n".join(lines))

        for item in self.pos_tree.get_children():
            self.pos_tree.delete(item)
        for p in positions:
            pnl = p.get("profit", 0)
            pnl_tag = "盈" if pnl >= 0 else "亏"
            self.pos_tree.insert("", "end", values=(
                p["ticket"], p["type"], p["volume"],
                f"${p['open_price']:.2f}", f"${p['current_price']:.2f}",
                f"${p['sl']:.2f}" if p["sl"] else "---",
                f"${pnl:+.2f}"
            ), tags=(pnl_tag,))
        self.pos_tree.tag_configure("盈", foreground=GREEN)
        self.pos_tree.tag_configure("亏", foreground=RED)

    # ------------------------------------------------------------------
    # 策略操作 (全部走嵌入式引擎，零CMD窗口)
    # ------------------------------------------------------------------
    def _toggle_engine(self):
        if self.engine.running:
            self.engine.stop()
            self.engine_btn.config(text="▶ 启动 B+T 自动交易", bg=GREEN)
            self._log("交易引擎已手动停止")
        else:
            if not self.data.connected:
                messagebox.showerror("错误", "MT5 未连接，请先打开 MT5 终端。")
                return
            confirm = messagebox.askyesno(
                "启动交易引擎",
                f"将在软件内部启动 B+T 双模型自动交易。\n\n"
                f"品种：{MT5_SYMBOL}  |  手数：{VOLUME}  |  止损：${MAX_RISK_R:.2f}\n"
                f"引擎在K线闭合瞬间判定信号，持仓持续守护。\n\n确认启动？"
            )
            if not confirm:
                return
            ok = self.engine.start()
            if ok:
                self.engine_btn.config(text="■ 停止交易引擎", bg=ACCENT)
            else:
                messagebox.showerror("错误", "引擎启动失败，请确认MT5已连接。")

    def _on_engine_state(self, state: dict):
        """引擎状态回调（暂用）"""
        pass

    def _quick_long(self):
        self._place_quick_trade("LONG")

    def _quick_short(self):
        self._place_quick_trade("SHORT")

    def _place_quick_trade(self, direction: str):
        if not self.data.connected:
            messagebox.showerror("错误", "MT5 未连接。")
            return

        dir_cn = "做多" if direction == "LONG" else "做空"
        confirm = messagebox.askyesno(f"确认{dir_cn}", f"方向：{dir_cn}\n手数：{VOLUME}\n\n确认下单？")
        if not confirm:
            return

        result = self.engine.quick_trade(direction)
        if result:
            self._log(f"[交易] {dir_cn} 开仓成功 | 单号={result['ticket']} | 入场=${result['price']:.2f}")
            messagebox.showinfo("成功", f"交易已开仓！\n单号：{result['ticket']}\n入场价：${result['price']:.2f}")
            self._load_history()
        else:
            self._log(f"[交易] {dir_cn} 失败")
            messagebox.showerror("失败", "下单失败，请检查MT5。")

    def _close_all(self):
        if not self.data.connected:
            messagebox.showerror("错误", "MT5 未连接。")
            return

        with self.data.lock:
            positions = list(self.data.positions)

        if not positions:
            messagebox.showinfo("提示", "当前没有持仓。")
            return

        confirm = messagebox.askyesno("一键平仓", f"确定平掉全部 {len(positions)} 个持仓吗？")
        if not confirm:
            return

        closed = self.engine.close_all()
        self._log(f"[平仓] 成功平掉 {closed}/{len(positions)} 个持仓")
        self._load_history()

    # ------------------------------------------------------------------
    # 交易记录
    # ------------------------------------------------------------------
    def _load_history(self):
        for item in self.hist_tree.get_children():
            self.hist_tree.delete(item)
        try:
            db.connect()
            trades = db.get_recent_trades(200)
            if not trades:
                db.close()
                return
            for t in reversed(trades):
                entry_t = t.get("entry_time", "")[:16] if t.get("entry_time") else ""
                pnl = t.get("profit_loss") or 0
                regime_en = t.get("market_regime", "")
                tag = "盈" if pnl >= 0 else "亏"
                self.hist_tree.insert("", "end", values=(
                    t.get("id", ""), entry_t, t.get("ticket", ""),
                    t.get("direction", ""), t.get("strategy_model", ""),
                    REGIME_CN.get(regime_en, regime_en), t.get("entry_price", ""),
                    t.get("exit_price") or "持仓中", f"${pnl:+.2f}",
                    t.get("exit_reason") or "持仓中",
                ), tags=(tag,))
            self.hist_tree.tag_configure("盈", foreground=GREEN)
            self.hist_tree.tag_configure("亏", foreground=RED)
        except Exception as e:
            self._log(f"[错误] 加载交易记录: {e}")

    # ------------------------------------------------------------------
    # 每日总结
    # ------------------------------------------------------------------
    def _load_summary(self):
        self.summary_text.delete(1.0, tk.END)
        try:
            db.connect()
            today = datetime.now().strftime("%Y-%m-%d")
            db.generate_daily_summary(today)

            summaries = db.get_summary(30)
            if not summaries:
                self.summary_text.insert(tk.END, "暂无每日总结数据。\n")
                db.close()
                return

            header = (f"{'日期':<12} {'交易数':>7} {'胜':>6} {'胜率':>6} "
                      f"{'盈亏':>10} {'盈亏比':>7} {'最佳R':>7} {'最差R':>7}\n")
            sep = "─" * 68 + "\n"
            self.summary_text.insert(tk.END, header + sep)

            for s in summaries:
                line = (
                    f"{s.get('trade_date','?'):<12} "
                    f"{s.get('total_trades',0):>7} "
                    f"{s.get('winning_trades',0):>6} "
                    f"{s.get('win_rate',0) or 0:>5.0f}% "
                    f"${s.get('total_pnl',0) or 0:>+9.2f} "
                    f"{s.get('profit_factor',0) or 0:>7.2f} "
                    f"{s.get('best_trade_r',0) or 0:>+6.2f}R "
                    f"{s.get('worst_trade_r',0) or 0:>+6.2f}R\n"
                )
                self.summary_text.insert(tk.END, line)

            tot_trades = sum(s.get("total_trades", 0) or 0 for s in summaries)
            tot_pnl = sum(s.get("total_pnl", 0) or 0 for s in summaries)
            self.summary_text.insert(tk.END, sep)
            self.summary_text.insert(tk.END,
                f"{'合计':<12} {tot_trades:>7} {'':>6} {'':>6} ${tot_pnl:>+9.2f}\n")

        except Exception as e:
            self._log(f"[错误] 加载每日总结: {e}")

    def _save_summary_txt(self):
        today = datetime.now().strftime("%Y-%m-%d")
        filename = f"总结_{today}.txt"
        filepath = os.path.join(os.path.dirname(__file__), "reports", filename)
        os.makedirs(os.path.dirname(filepath), exist_ok=True)

        content = self.summary_text.get(1.0, tk.END)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(f"XAUUSD B+T M1 每日总结 — {today}\n")
            f.write("=" * 68 + "\n")
            f.write(content)

        self._log(f"总结已保存: {filepath}")
        messagebox.showinfo("已保存", f"每日总结已保存到：\n{filepath}")

    # ------------------------------------------------------------------
    # 工具
    # ------------------------------------------------------------------
    def _log(self, msg: str):
        ts = datetime.now(BJT).strftime("%H:%M:%S")
        self.log_text.insert(tk.END, f"[{ts}] {msg}\n")
        self.log_text.see(tk.END)

    def run(self):
        self._log("交易管理台已启动")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.mainloop()

    def _on_close(self):
        if self.engine.running:
            self.engine.stop()
        self.data.stop()
        self.root.destroy()


if __name__ == "__main__":
    app = TradingDesk()
    app.run()
