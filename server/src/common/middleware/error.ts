import { Request, Response, NextFunction } from 'express';
import { fail } from '../utils/response';

// 全局错误处理中间件
export function errorHandler(err: Error, req: Request, res: Response, _next: NextFunction) {
  console.error(`[Error] ${req.method} ${req.path}:`, err.message);
  console.error(err.stack);

  return res.status(500).json(fail('服务器内部错误'));
}

// 404 处理
export function notFoundHandler(req: Request, res: Response) {
  return res.status(404).json(fail(`接口不存在: ${req.method} ${req.path}`));
}
