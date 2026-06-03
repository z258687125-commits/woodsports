import { AppDataSource } from '../../config/database';
import { User } from '../user/user.entity';
import { UserRole } from '../../common/constants/enums';
import bcrypt from 'bcryptjs';
import jwt from 'jsonwebtoken';
import { config } from '../../config';

const userRepo = () => AppDataSource.getRepository(User);

export class AuthService {
  async login(username: string, password: string) {
    const user = await userRepo().findOne({ where: { username, enabled: true } });
    if (!user) {
      throw new Error('用户名或密码错误');
    }

    const valid = await bcrypt.compare(password, user.password);
    if (!valid) {
      throw new Error('用户名或密码错误');
    }

    const token = this.generateToken(user);
    return {
      token,
      user: {
        id: user.id,
        username: user.username,
        nickname: user.nickname,
        role: user.role,
        venueId: user.venueId,
      },
    };
  }

  async register(data: { username: string; password: string; nickname?: string; phone?: string }) {
    const exist = await userRepo().findOne({ where: { username: data.username } });
    if (exist) {
      throw new Error('用户名已存在');
    }

    const hashedPwd = await bcrypt.hash(data.password, 10);
    const user = userRepo().create({
      username: data.username,
      password: hashedPwd,
      nickname: data.nickname || data.username,
      phone: data.phone,
      role: UserRole.MEMBER,
    });
    await userRepo().save(user);

    const token = this.generateToken(user);
    return {
      token,
      user: {
        id: user.id,
        username: user.username,
        nickname: user.nickname,
        role: user.role,
      },
    };
  }

  private generateToken(user: User): string {
    return jwt.sign(
      { userId: user.id, username: user.username, role: user.role, venueId: user.venueId },
      config.jwt.secret,
      { expiresIn: config.jwt.expiresIn as any },
    );
  }
}
