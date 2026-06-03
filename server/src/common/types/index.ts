// 球馆管理系统 - 请求上下文类型扩展
import { Request } from 'express';

export interface AuthUser {
  userId: number;
  username: string;
  role: string;
  venueId?: number;
}

export interface AppRequest extends Request {
  user?: AuthUser;
}
