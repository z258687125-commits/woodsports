import { Request, Response } from 'express';
import { AuthService } from './auth.service';
import { success, fail } from '../../common/utils/response';

const authService = new AuthService();

export class AuthController {
  async login(req: Request, res: Response) {
    try {
      const { username, password } = req.body;
      if (!username || !password) {
        return res.status(400).json(fail('用户名和密码不能为空'));
      }
      const result = await authService.login(username, password);
      return res.json(success(result, '登录成功'));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async register(req: Request, res: Response) {
    try {
      const { username, password, nickname, phone } = req.body;
      if (!username || !password) {
        return res.status(400).json(fail('用户名和密码不能为空'));
      }
      const result = await authService.register({ username, password, nickname, phone });
      return res.status(201).json(success(result, '注册成功'));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async profile(req: any, res: Response) {
    try {
      const userRepo = () => require('../../config/database').AppDataSource.getRepository(require('../user/user.entity').User);
      const user = await userRepo().findOne({ where: { id: req.user.userId } });
      if (!user) {
        return res.status(404).json(fail('用户不存在'));
      }
      const { password, ...safeUser } = user;
      return res.json(success(safeUser));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }
}
