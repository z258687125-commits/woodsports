import { Response } from 'express';
import { VenueService } from './venue.service';
import { success, fail } from '../../common/utils/response';

const service = new VenueService();

export class VenueController {
  async list(_req: any, res: Response) {
    try {
      const list = await service.findAll();
      return res.json(success(list));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async detail(req: any, res: Response) {
    try {
      const venue = await service.findById(Number(req.params.id));
      if (!venue) return res.status(404).json(fail('场馆不存在'));
      return res.json(success(venue));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async create(req: any, res: Response) {
    try {
      const venue = await service.create(req.body);
      return res.status(201).json(success(venue, '创建成功'));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async update(req: any, res: Response) {
    try {
      const venue = await service.update(Number(req.params.id), req.body);
      if (!venue) return res.status(404).json(fail('场馆不存在'));
      return res.json(success(venue, '更新成功'));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async remove(req: any, res: Response) {
    try {
      const result = await service.remove(Number(req.params.id));
      return res.json(success(result, '已禁用'));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }
}
