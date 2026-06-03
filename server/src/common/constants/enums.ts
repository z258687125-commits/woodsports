// 场馆类型枚举
export enum CourtType {
  BASKETBALL = 'basketball',       // 篮球
  BADMINTON = 'badminton',         // 羽毛球
  TABLE_TENNIS = 'table_tennis',   // 乒乓球
  TENNIS = 'tennis',               // 网球
  VOLLEYBALL = 'volleyball',       // 排球
  FOOTBALL = 'football',           // 足球
  SWIMMING = 'swimming',           // 游泳
  FITNESS = 'fitness',             // 健身
  OTHER = 'other',                 // 其他
}

// 场地状态
export enum CourtStatus {
  AVAILABLE = 'available',     // 可用
  MAINTENANCE = 'maintenance', // 维护中
  CLOSED = 'closed',           // 关闭
}

// 订单状态
export enum OrderStatus {
  PENDING = 'pending',           // 待支付
  PAID = 'paid',                 // 已支付
  CANCELLED = 'cancelled',       // 已取消
  REFUNDED = 'refunded',         // 已退款
  COMPLETED = 'completed',       // 已完成
}

// 用户角色
export enum UserRole {
  SUPER_ADMIN = 'super_admin', // 超级管理员
  ADMIN = 'admin',             // 场馆管理员
  STAFF = 'staff',             // 员工/前台
  COACH = 'coach',             // 教练
  MEMBER = 'member',           // 会员用户
}

// 会员卡类型
export enum MembershipType {
  COUNT_CARD = 'count_card',       // 次卡
  STORED_CARD = 'stored_card',     // 储值卡
  PERIOD_CARD = 'period_card',     // 期限卡（月/季/年）
}

// 支付方式
export enum PaymentMethod {
  WECHAT = 'wechat',       // 微信支付
  ALIPAY = 'alipay',       // 支付宝
  CARD_BALANCE = 'card_balance', // 会员卡余额
  COUNT_DEDUCT = 'count_deduct', // 次卡抵扣
  CASH = 'cash',           // 现金
  OTHER = 'other',
}

// 支付状态
export enum PaymentStatus {
  PENDING = 'pending',
  SUCCESS = 'success',
  FAILED = 'failed',
  REFUNDED = 'refunded',
}

// 性别
export enum Gender {
  MALE = 'male',
  FEMALE = 'female',
  UNKNOWN = 'unknown',
}

// 星期几（用于价格规则）
export enum DayOfWeek {
  MONDAY = 1,
  TUESDAY = 2,
  WEDNESDAY = 3,
  THURSDAY = 4,
  FRIDAY = 5,
  SATURDAY = 6,
  SUNDAY = 0,
}
