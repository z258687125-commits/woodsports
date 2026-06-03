"""
数据库模块 — SQLite本地存储
每天都要记录行情数据和交易记录
"""

import sqlite3
import json
import os
from datetime import datetime
from typing import Optional, List, Dict

from config.settings import SQLITE_DB_PATH

os.makedirs(os.path.dirname(SQLITE_DB_PATH), exist_ok=True)


class Database:
    """SQLite 数据库管理器"""

    def __init__(self, db_path: str = None):
        self.db_path = db_path or SQLITE_DB_PATH
        self.conn: Optional[sqlite3.Connection] = None

    def connect(self):
        """连接数据库"""
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")  # 提高并发性能
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._create_tables()

    def _create_tables(self):
        """创建所有表"""
        cur = self.conn.cursor()

        # 1. 行情数据 (OHLC)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS ohlc_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL DEFAULT 'XAUUSD',
                timeframe TEXT NOT NULL,
                open_time TEXT NOT NULL,
                open_price REAL,
                high_price REAL,
                low_price REAL,
                close_price REAL,
                tick_volume INTEGER,
                spread INTEGER,
                UNIQUE(symbol, timeframe, open_time)
            )
        """)

        # 2. 交易记录
        cur.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket INTEGER,
                symbol TEXT DEFAULT 'XAUUSD',
                direction TEXT,
                strategy_model TEXT,
                session_zone TEXT,
                market_regime TEXT,
                entry_time TEXT,
                exit_time TEXT,
                entry_price REAL,
                exit_price REAL,
                volume REAL DEFAULT 0.01,
                stop_loss REAL,
                take_profit REAL,
                profit_loss REAL,
                profit_loss_r REAL,
                exit_reason TEXT,
                consecutive_losses_before INTEGER,
                atr_at_entry REAL,
                spread_at_entry INTEGER,
                snapshots TEXT,
                notes TEXT,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        """)

        # 索引
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_trades_entry_time
            ON trades(entry_time)
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_trades_strategy
            ON trades(strategy_model)
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_ohlc_symbol_tf_time
            ON ohlc_data(symbol, timeframe, open_time)
        """)

        # 3. 每日汇总
        cur.execute("""
            CREATE TABLE IF NOT EXISTS daily_summary (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trade_date TEXT NOT NULL UNIQUE,
                total_trades INTEGER,
                winning_trades INTEGER,
                losing_trades INTEGER,
                win_rate REAL,
                total_pnl REAL,
                max_consecutive_losses INTEGER,
                best_trade_r REAL,
                worst_trade_r REAL,
                avg_r_per_trade REAL,
                profit_factor REAL,
                model_a_pnl REAL DEFAULT 0,
                model_b_pnl REAL DEFAULT 0,
                model_c_pnl REAL DEFAULT 0,
                best_session TEXT,
                worst_session TEXT,
                notes TEXT,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        """)

        # 4. 策略配置快照
        cur.execute("""
            CREATE TABLE IF NOT EXISTS strategy_configs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                version TEXT,
                model TEXT,
                param_name TEXT,
                param_value TEXT,
                effective_from TEXT,
                effective_to TEXT,
                change_reason TEXT,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        """)

        # 5. 每日风控日志
        cur.execute("""
            CREATE TABLE IF NOT EXISTS risk_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                event_type TEXT,
                details TEXT,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        """)

        self.conn.commit()

    def close(self):
        """关闭连接"""
        if self.conn:
            self.conn.close()
            self.conn = None

    # ------------------------------------------------------------------
    # 行情数据
    # ------------------------------------------------------------------
    def insert_ohlc(self, symbol: str, timeframe: str, data: dict) -> bool:
        """插入一条OHLC数据"""
        try:
            self.conn.execute("""
                INSERT OR REPLACE INTO ohlc_data
                (symbol, timeframe, open_time, open_price, high_price,
                 low_price, close_price, tick_volume, spread)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                symbol, timeframe, data['time'],
                data['open'], data['high'], data['low'], data['close'],
                data.get('tick_volume', 0), data.get('spread', 0)
            ))
            self.conn.commit()
            return True
        except Exception as e:
            print(f"[DB] 插入OHLC失败: {e}")
            return False

    def insert_ohlc_batch(self, symbol: str, timeframe: str, rows: List[Dict]):
        """批量插入OHLC"""
        for row in rows:
            self.insert_ohlc(symbol, timeframe, row)

    # ------------------------------------------------------------------
    # 交易记录
    # ------------------------------------------------------------------
    def insert_trade(self, trade: Dict) -> int:
        """插入一条交易记录，返回id"""
        snapshots_json = json.dumps(trade.get('snapshots', {})) \
            if trade.get('snapshots') else None

        cur = self.conn.execute("""
            INSERT INTO trades
            (ticket, symbol, direction, strategy_model, session_zone,
             market_regime, entry_time, exit_time, entry_price, exit_price,
             volume, stop_loss, take_profit, profit_loss, profit_loss_r,
             exit_reason, consecutive_losses_before, atr_at_entry,
             spread_at_entry, snapshots, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            trade.get('ticket'),
            trade.get('symbol', 'XAUUSD'),
            trade.get('direction'),
            trade.get('strategy_model'),
            trade.get('session_zone'),
            trade.get('market_regime'),
            trade.get('entry_time'),
            trade.get('exit_time'),
            trade.get('entry_price'),
            trade.get('exit_price'),
            trade.get('volume', 0.01),
            trade.get('stop_loss'),
            trade.get('take_profit'),
            trade.get('profit_loss'),
            trade.get('profit_loss_r'),
            trade.get('exit_reason'),
            trade.get('consecutive_losses_before'),
            trade.get('atr_at_entry'),
            trade.get('spread_at_entry'),
            snapshots_json,
            trade.get('notes'),
        ))
        self.conn.commit()
        return cur.lastrowid

    # ------------------------------------------------------------------
    # 每日汇总
    # ------------------------------------------------------------------
    def generate_daily_summary(self, trade_date: str = None):
        """生成每日交易汇总"""
        if trade_date is None:
            trade_date = datetime.now().strftime("%Y-%m-%d")

        cur = self.conn.cursor()

        # 汇总当天的交易
        row = cur.execute("""
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN profit_loss > 0 THEN 1 ELSE 0 END) as wins,
                SUM(CASE WHEN profit_loss < 0 THEN 1 ELSE 0 END) as losses,
                ROUND(SUM(CASE WHEN profit_loss > 0 THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) as win_rate,
                ROUND(SUM(profit_loss), 2) as total_pnl,
                ROUND(MAX(profit_loss_r), 2) as best_r,
                ROUND(MIN(profit_loss_r), 2) as worst_r,
                ROUND(AVG(profit_loss_r), 3) as avg_r,
                ROUND(SUM(CASE WHEN profit_loss > 0 THEN profit_loss ELSE 0 END) /
                      NULLIF(ABS(SUM(CASE WHEN profit_loss < 0 THEN profit_loss ELSE 0 END)), 0), 2) as pf,
                ROUND(SUM(CASE WHEN strategy_model='A' THEN profit_loss ELSE 0 END), 2) as model_a,
                ROUND(SUM(CASE WHEN strategy_model='B' THEN profit_loss ELSE 0 END), 2) as model_b,
                ROUND(SUM(CASE WHEN strategy_model='C' THEN profit_loss ELSE 0 END), 2) as model_c,
                MAX(consecutive_losses_before) as max_consec_loss
            FROM trades
            WHERE date(entry_time) = ?
        """, (trade_date,)).fetchone()

        if row and row['total'] > 0:
            cur.execute("""
                INSERT OR REPLACE INTO daily_summary
                (trade_date, total_trades, winning_trades, losing_trades,
                 win_rate, total_pnl, max_consecutive_losses,
                 best_trade_r, worst_trade_r, avg_r_per_trade,
                 profit_factor, model_a_pnl, model_b_pnl, model_c_pnl)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                trade_date, row['total'], row['wins'], row['losses'],
                row['win_rate'], row['total_pnl'], row['max_consec_loss'],
                row['best_r'], row['worst_r'], row['avg_r'],
                row['pf'], row['model_a'], row['model_b'], row['model_c'],
            ))
            self.conn.commit()
            return dict(row)

        return None

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------
    def get_trades_today(self) -> List[Dict]:
        """获取今天的交易记录"""
        trade_date = datetime.now().strftime("%Y-%m-%d")
        cur = self.conn.cursor()
        rows = cur.execute("""
            SELECT * FROM trades
            WHERE date(entry_time) = ?
            ORDER BY entry_time
        """, (trade_date,)).fetchall()
        return [dict(r) for r in rows]

    def get_recent_trades(self, count: int = 10) -> List[Dict]:
        """获取最近的交易记录"""
        cur = self.conn.cursor()
        rows = cur.execute("""
            SELECT * FROM trades
            ORDER BY id DESC LIMIT ?
        """, (count,)).fetchall()
        return [dict(r) for r in rows]

    def get_summary(self, days: int = 7) -> List[Dict]:
        """获取最近N天的汇总"""
        cur = self.conn.cursor()
        rows = cur.execute("""
            SELECT * FROM daily_summary
            ORDER BY trade_date DESC LIMIT ?
        """, (days,)).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # 风险日志
    # ------------------------------------------------------------------
    def log_risk_event(self, event_type: str, details: Dict):
        """记录风控事件"""
        self.conn.execute("""
            INSERT INTO risk_log (timestamp, event_type, details)
            VALUES (?, ?, ?)
        """, (
            datetime.now().isoformat(),
            event_type,
            json.dumps(details, ensure_ascii=False)
        ))
        self.conn.commit()


# 全局单例
db = Database()
