import { AppDataSource } from '../../config/database';
import { User } from './user.entity';
import { Membership } from '../membership/membership.entity';
import { UserRole } from '../../common/constants/enums';
import bcrypt from 'bcryptjs';

const userRepo = () => AppDataSource.getRepository(User);
const memberRepo = () => AppDataSource.getRepository(Membership);

export class UserService {
  async findAll(page: number = 1, pageSize: number = 20) {
    const [list, total] = await userRepo().findAndCount({
      select: { id: true, username: true, nickname: true, phone: true, email: true, role: true, points: true, enabled: true, createdAt: true },
      order: { createdAt: 'DESC' },
      skip: (page - 1) * pageSize,
      take: pageSize,
    });
    return { list, total, page, pageSize, totalPages: Math.ceil(total / pageSize) };
  }

  async findById(id: number) {
    return userRepo().findOne({
      where: { id },
      select: { id: true, username: true, nickname: true, avatar: true, phone: true, email: true, gender: true, role: true, venueId: true, points: true, enabled: true, createdAt: true },
    });
  }

  async update(id: number, data: Partial<User>) {
    await userRepo().update(id, data);
    return this.findById(id);
  }

  async toggleStatus(id: number) {
    const user = await userRepo().findOne({ where: { id } });
    if (!user) throw new Error('用户不存在');
    user.enabled = !user.enabled;
    return userRepo().save(user);
  }

  // 获取用户的会员卡
  async getUserMemberships(userId: number) {
    return memberRepo().find({ where: { userId, active: true }, order: { createdAt: 'DESC' } });
  }
}
