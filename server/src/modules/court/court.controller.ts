import { Response } from 'express';
import { CourtService } from './court.service';
import { success, fail } from '../../common/utils/response';

const service = new CourtService();

export class CourtController {
  async list(req: any, res: Response) {
    try {
      const list = await service.findByVenue(Number(req.params.venueId));
      return res.json(success(list));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async detail(req: any, res: Response) {
    try {
      const court = await service.findById(Number(req.params.id));
      if (!court) return res.status(404).json(fail('场地不存在'));
      return res.json(success(court));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async create(req: any, res: Response) {
    try {
      const court = await service.create({ ...req.body, venueId: Number(req.params.venueId) });
      return res.status(201).json(success(court, '创建成功'));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async update(req: any, res: Response) {
    try {
      const court = await service.update(Number(req.params.id), req.body);
      if (!court) return res.status(404).json(fail('场地不存在'));
      return res.json(success(court, '更新成功'));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async remove(req: any, res: Response) {
    try {
      await service.remove(Number(req.params.id));
      return res.json(success(null, '已关闭'));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async setPricing(req: any, res: Response) {
    try {
      const result = await service.setPricing(Number(req.params.id), req.body);
      return res.json(success(result, '价格设置成功'));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async getPricings(req: any, res: Response) {
    try {
      const list = await service.getPricings(Number(req.params.id));
      return res.json(success(list));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }
}
