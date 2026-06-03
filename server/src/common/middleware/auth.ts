import { AppRequest } from '../types';
import { fail } from '../utils/response';
import jwt from 'jsonwebtoken';
import { config } from '../../config';

// JWT 认证中间件
export function authMiddleware(req: AppRequest, res: any, next: any) {
  const authHeader = req.headers.authorization;

  if (!authHeader || !authHeader.startsWith('Bearer ')) {
    return res.status(401).json(fail('未登录，请先登录'));
  }

  const token = authHeader.split(' ')[1];

  try {
    const decoded = jwt.verify(token, config.jwt.secret) as any;
    req.user = {
      userId: decoded.userId,
      username: decoded.username,
      role: decoded.role,
      venueId: decoded.venueId,
    };
    next();
  } catch (err) {
    return res.status(401).json(fail('登录已过期，请重新登录'));
  }
}

// 角色权限中间件
export function roleGuard(...roles: string[]) {
  return (req: AppRequest, res: any, next: any) => {
    if (!req.user) {
      return res.status(401).json(fail('未登录'));
    }
    if (!roles.includes(req.user.role)) {
      return res.status(403).json(fail('权限不足'));
    }
    next();
  };
}
