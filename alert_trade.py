"""
alert_trade.py — XAUUSD 目标价位触发 + 自动下单 + 飞书通知
到达 4366 ± 2 美元时，自动下 0.1 手空单，并发送飞书消息
"""

# 导入库
import MetaTrader5 as mt5    # MT5 交易平台接口：拿价格、下单
import requests              # HTTP 请求：发飞书通知
import time                 # 休眠
import datetime             # 当前时间

# ==================== 配置 ====================

# MT5 账户信息
MT5_ACCOUNT = 60071679      # Demo 账户号
MT5_PASSWORD = ""            # 密码留空——你 MT5 已经登录了，跳过密码登录
MT5_SERVER = "TMGM"         # 服务器名

# 交易参数
SYMBOL = "XAUUSD"           # 品种
VOLUME = 0.1                # 手数
ORDER_TYPE = "SELL"         # 空单（卖出）

# 触发条件
TARGET_PRICE = 4366.0       # 目标价位
RANGE = 2.0                 # ±2 美元区间，即 4364 ~ 4368

# 有效期（从启动时算起）
EXPIRE_DAYS = 3             # 3 天后未触发则退出

# 飞书机器人 Webhook 地址
FEISHU_URL = "https://open.feishu.cn/open-apis/bot/v2/hook/3baca924-e895-4ee6-b50a-095d20d66d51"

# ==================== 函数 ====================

def get_price():
    """从 MT5 获取 XAUUSD 当前买价，失败返回 None"""
    tick = mt5.symbol_info_tick(SYMBOL)          # 获取实时报价（bid=卖价, ask=买价）
    if tick is None:                             # MT5 返回 None = 报价获取失败
        print("获取报价失败: {}".format(mt5.last_error()))  # 打印错误信息
        return None
    return tick.bid                              # bid = 买价，空单成交用 bid


def send_feishu(price, ticket, volume):
    """发送飞书通知：成交价格、单号、手数"""
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")  # 格式化当前时间
    text = (
        "🔔 XAUUSD 价位触发\n\n"
        "目标价位: {}\n"
        "成交价格: {}\n"
        "下单方向: {} {}手\n"
        "订单编号: {}\n"
        "账户: {} (Demo)\n"
        "时间: {}".format(
            TARGET_PRICE, price, "卖出（空单）", volume, ticket, MT5_ACCOUNT, now
        )
    )
    msg = {"msg_type": "text", "content": {"text": text}}  # 飞书文本消息格式
    try:
        r = requests.post(FEISHU_URL, json=msg, timeout=10)  # POST 发送
        if r.json().get("StatusCode") == 0:                  # 飞书返回 0 表示成功
            print("飞书通知发送成功")
        else:
            print("飞书通知失败: {}".format(r.text))
    except Exception as e:
        print("飞书请求异常: {}".format(e))


def place_sell_order():
    """下 0.1 手市价空单，返回订单编号，失败返回 None"""
    tick = mt5.symbol_info_tick(SYMBOL)          # 再次获取报价，确保最新 bid
    if tick is None:
        print("下单前获取报价失败")
        return None

    request = {
        "action": mt5.TRADE_ACTION_DEAL,         # 市价单（立即成交）
        "symbol": SYMBOL,                        # 品种：XAUUSD
        "volume": VOLUME,                        # 手数：0.1
        "type": mt5.ORDER_TYPE_SELL,             # 方向：卖出（空单）
        "price": tick.bid,                       # 用当前买价成交
        "deviation": 50,                         # 允许 50 点滑点（大于 SL_SLIPPAGE）
        "magic": 4366,                           # 魔术号，标识此脚本下的单
        "comment": "alert_4366",                 # 备注
        "type_time": mt5.ORDER_TIME_GTC,         # 订单有效期：直到取消
        "type_filling": mt5.ORDER_FILLING_IOC,   # 成交方式：立即成交或取消
    }

    result = mt5.order_send(request)             # 发送订单到 MT5
    if result.retcode != mt5.TRADE_RETCODE_DONE: # retcode ≠ 完成 = 下单失败
        print("下单失败: {} 错误码: {}".format(result.comment, result.retcode))
        return None

    print("下单成功! 单号: {}  成交价: {}  手数: {}".format(
        result.order, result.price, result.volume))
    return result.order                          # 返回订单编号


# ==================== 主逻辑 ====================

def main():
    """主函数：连接 MT5 → 循环监控 → 触发下单 → 通知退出"""
    print("=" * 50)
    print("XAUUSD 价位监控 + 自动下单")
    print("目标: {} ± {}  方向: 卖出空单  {}手".format(TARGET_PRICE, RANGE, VOLUME))
    print("=" * 50)

    # 1. 连接 MT5
    if not mt5.initialize():
        print("MT5 初始化失败: {}".format(mt5.last_error()))
        return
    print("MT5 已连接")

    # 如果 MT5 未登录，用账户密码登录
    if not mt5.account_info():
        if MT5_PASSWORD:
            mt5.login(MT5_ACCOUNT, MT5_PASSWORD, MT5_SERVER)
        else:
            print("请先在 MT5 桌面端登录账户，然后重新运行脚本")
            mt5.shutdown()
            return
    account = mt5.account_info()
    print("账户: {}  服务器: {}".format(account.login, account.server))

    # 2. 开始监控
    start_time = datetime.datetime.now()         # 记录启动时间
    expire = start_time + datetime.timedelta(days=EXPIRE_DAYS)  # 计算过期时间
    print("启动时间: {}".format(start_time.strftime("%Y-%m-%d %H:%M:%S")))
    print("过期时间: {}".format(expire.strftime("%Y-%m-%d %H:%M:%S")))
    print("-" * 50)

    while True:                                  # 主循环
        # 检查是否超过 3 天有效期
        if datetime.datetime.now() > expire:
            print("已过 {} 天有效期，未触发，脚本退出".format(EXPIRE_DAYS))
            break

        price = get_price()                      # 从 MT5 拿买价
        if price is None:                        # 拿不到报价
            time.sleep(1)
            continue

        now = datetime.datetime.now().strftime("%H:%M:%S")
        print("{}  bid={}".format(now, price))   # 打印日志

        # 判断价格是否进入目标区间
        if TARGET_PRICE - RANGE <= price <= TARGET_PRICE + RANGE:
            print(">>> 触发！价格 {} 在 {}~{} 区间内".format(
                price, TARGET_PRICE - RANGE, TARGET_PRICE + RANGE))

            ticket = place_sell_order()           # 下空单
            if ticket:
                send_feishu(price, ticket, VOLUME) # 飞书通知
                print(">>> 任务完成，单号: {}".format(ticket))
            else:
                print(">>> 下单失败，请检查 MT5")
            break                                 # 退出循环

        time.sleep(1)                             # 等 1 秒

    # 3. 断开 MT5
    mt5.shutdown()
    print("MT5 已断开，脚本结束")


# ==================== 入口 ====================
if __name__ == "__main__":
    main()
