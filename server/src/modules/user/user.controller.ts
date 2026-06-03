import { Response } from 'express';
import { UserService } from './user.service';
import { success, fail, pageResult } from '../../common/utils/response';

const service = new UserService();

export class UserController {
  async list(req: any, res: Response) {
    try {
      const { page = 1, pageSize = 20 } = req.query;
      const result = await service.findAll(Number(page), Number(pageSize));
      return res.json(success(pageResult(result.list, result.total, result.page, result.pageSize)));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async detail(req: any, res: Response) {
    try {
      const user = await service.findById(Number(req.params.id));
      if (!user) return res.status(404).json(fail('用户不存在'));
      return res.json(success(user));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async update(req: any, res: Response) {
    try {
      const user = await service.update(Number(req.params.id), req.body);
      return res.json(success(user, '更新成功'));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async toggleStatus(req: any, res: Response) {
    try {
      const user = await service.toggleStatus(Number(req.params.id));
      return res.json(success(user));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async myMemberships(req: any, res: Response) {
    try {
      const list = await service.getUserMemberships(req.user.userId);
      return res.json(success(list));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }
}
