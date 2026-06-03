import { Response } from 'express';
import { BookingService } from './booking.service';
import { success, fail, pageResult } from '../../common/utils/response';

const service = new BookingService();

export class BookingController {
  async create(req: any, res: Response) {
    try {
      const order = await service.createBooking(req.user.userId, req.body);
      return res.status(201).json(success(order, '预订成功'));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async availableSlots(req: any, res: Response) {
    try {
      const { venueId, date, courtType } = req.query;
      if (!venueId || !date) {
        return res.status(400).json(fail('venueId 和 date 为必填'));
      }
      const slots = await service.getAvailableSlots(Number(venueId), date as string, courtType as string);
      return res.json(success(slots));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async myOrders(req: any, res: Response) {
    try {
      const { page = 1, pageSize = 20 } = req.query;
      const result = await service.getUserOrders(req.user.userId, Number(page), Number(pageSize));
      return res.json(success(pageResult(result.list, result.total, result.page, result.pageSize)));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async cancel(req: any, res: Response) {
    try {
      const order = await service.cancelOrder(Number(req.params.id), req.user.userId, req.body?.reason);
      return res.json(success(order, '取消成功'));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }

  async allOrders(req: any, res: Response) {
    try {
      const { venueId, page = 1, pageSize = 20 } = req.query;
      const result = await service.getAllOrders(venueId ? Number(venueId) : undefined, Number(page), Number(pageSize));
      return res.json(success(pageResult(result.list, result.total, result.page, result.pageSize)));
    } catch (err: any) {
      return res.status(400).json(fail(err.message));
    }
  }
}
