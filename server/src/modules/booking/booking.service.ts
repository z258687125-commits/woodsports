import { AppDataSource } from '../../config/database';
import { Order } from './order.entity';
import { Court } from '../court/court.entity';
import { CourtPricing } from '../court/court-pricing.entity';
import { OrderStatus } from '../../common/constants/enums';
import { Not } from 'typeorm';

const orderRepo = () => AppDataSource.getRepository(Order);
const courtRepo = () => AppDataSource.getRepository(Court);
const pricingRepo = () => AppDataSource.getRepository(CourtPricing);

function pad(n: number): string {
  return n.toString().padStart(2, '0');
}

function genOrderNo(): string {
  const now = new Date();
  const y = now.getFullYear().toString().slice(2);
  const rand = Math.floor(Math.random() * 1000).toString().padStart(3, '0');
  return 'WS' + y + pad(now.getMonth() + 1) + pad(now.getDate()) +
    pad(now.getHours()) + pad(now.getMinutes()) + pad(now.getSeconds()) + rand;
}

export class BookingService {
  async createBooking(userId: number, data: {
    courtId: number;
    bookingDate: string;
    startTime: string;
    endTime: string;
    remark?: string;
  }) {
    const court = await courtRepo().findOne({ where: { id: data.courtId }, relations: { venue: true } });
    if (!court) throw new Error('场地不存在');

    // 检查时段冲突
    const orders = await orderRepo().find({
      where: {
        courtId: data.courtId,
        bookingDate: data.bookingDate,
        status: Not(OrderStatus.CANCELLED),
      },
    });
    for (const o of orders) {
      if (data.startTime < o.endTime && data.endTime > o.startTime) {
        throw new Error('该时段 ' + o.startTime + '-' + o.endTime + ' 已被预订');
      }
    }

    // 计算价格
    const dayOfWeek = new Date(data.bookingDate).getDay();
    const pricing = await pricingRepo().findOne({
      where: { courtId: data.courtId, dayOfWeek },
    });

    const startHour = parseInt(data.startTime.split(':')[0]);
    const endHour = parseInt(data.endTime.split(':')[0]);
    const hours = endHour - startHour;
    const unitPrice = pricing?.price || 50;
    const totalAmount = unitPrice * hours;

    const order = orderRepo().create({
      orderNo: genOrderNo(),
      userId,
      courtId: data.courtId,
      venueId: court.venueId,
      bookingDate: data.bookingDate,
      startTime: data.startTime,
      endTime: data.endTime,
      duration: hours,
      totalAmount,
      paidAmount: totalAmount,
      status: OrderStatus.PENDING,
      remark: data.remark,
    });

    return orderRepo().save(order);
  }

  async getAvailableSlots(venueId: number, date: string, courtType?: string) {
    const where: any = { venueId, status: 'available' };
    if (courtType) where.courtType = courtType;

    const courts = await courtRepo().find({ where });
    const dayOfWeek = new Date(date).getDay();

    const result = [];
    for (const court of courts) {
      const pricings = await pricingRepo().find({
        where: { courtId: court.id, dayOfWeek },
        order: { startTime: 'ASC' },
      });

      const bookedOrders = await orderRepo().find({
        where: {
          courtId: court.id,
          bookingDate: date,
          status: Not(OrderStatus.CANCELLED),
        },
      });

      result.push({
        courtId: court.id,
        courtName: court.name,
        courtType: court.courtType,
        capacity: court.capacity,
        pricings: pricings.map(p => ({
          startTime: p.startTime,
          endTime: p.endTime,
          price: p.price,
          memberPrice: p.memberPrice,
        })),
        booked: bookedOrders.map(o => ({
          startTime: o.startTime,
          endTime: o.endTime,
        })),
      });
    }

    return result;
  }

  async getUserOrders(userId: number, page: number = 1, pageSize: number = 20) {
    const [list, total] = await orderRepo().findAndCount({
      where: { userId },
      relations: { court: { venue: true } },
      order: { createdAt: 'DESC' },
      skip: (page - 1) * pageSize,
      take: pageSize,
    });
    return { list, total, page, pageSize, totalPages: Math.ceil(total / pageSize) };
  }

  async cancelOrder(orderId: number, userId: number, reason?: string) {
    const order = await orderRepo().findOne({ where: { id: orderId } });
    if (!order) throw new Error('订单不存在');
    if (order.userId !== userId) throw new Error('无权操作');
    if (order.status === OrderStatus.CANCELLED) throw new Error('订单已取消');

    order.status = OrderStatus.CANCELLED;
    order.cancelReason = reason || '用户取消';
    return orderRepo().save(order);
  }

  async getAllOrders(venueId?: number, page: number = 1, pageSize: number = 20) {
    const where: any = {};
    if (venueId) where.venueId = venueId;

    const [list, total] = await orderRepo().findAndCount({
      where,
      relations: { court: true, user: true },
      order: { createdAt: 'DESC' },
      skip: (page - 1) * pageSize,
      take: pageSize,
    });
    return { list, total, page, pageSize, totalPages: Math.ceil(total / pageSize) };
  }
}
