import { AppDataSource } from '../../config/database';
import { User } from '../../modules/user/user.entity';
import { Venue } from '../../modules/venue/venue.entity';
import { Court } from '../../modules/court/court.entity';
import { CourtPricing } from '../../modules/court/court-pricing.entity';
import { UserRole, CourtType } from '../../common/constants/enums';
import bcrypt from 'bcryptjs';

export async function seed() {
  const userRepo = AppDataSource.getRepository(User);
  const venueRepo = AppDataSource.getRepository(Venue);
  const courtRepo = AppDataSource.getRepository(Court);
  const pricingRepo = AppDataSource.getRepository(CourtPricing);

  const seedPwd = process.env.SEED_ADMIN_PASSWORD;
  if (!seedPwd) {
    console.log('⚠️  未设置 SEED_ADMIN_PASSWORD，跳过种子数据');
    return;
  }

  const existAdmin = await userRepo.findOne({ where: { username: 'admin' } });
  if (!existAdmin) {
    const admin = userRepo.create({
      username: 'admin',
      password: await bcrypt.hash(seedPwd, 10),
      nickname: '超级管理员',
      role: UserRole.SUPER_ADMIN,
      phone: '13800000000',
    });
    await userRepo.save(admin);
    console.log('✅ 管理员已创建');
  }

  const venues = await venueRepo.find();
  if (venues.length === 0) {
    const venue = venueRepo.create({
      name: 'WoodSport 运动中心',
      address: '北京市朝阳区体育南路88号',
      phone: '010-88886666',
      openTime: '08:00',
      closeTime: '22:00',
      description: '专业综合运动场馆，包含篮球、羽毛球、乒乓球等多种场地',
    });
    await venueRepo.save(venue);
    console.log('✅ 示例场馆已创建');

    const courts = [
      { name: '篮球全场A', courtType: CourtType.BASKETBALL, capacity: 10 },
      { name: '篮球半场B', courtType: CourtType.BASKETBALL, capacity: 6 },
      { name: '羽毛球1号', courtType: CourtType.BADMINTON, capacity: 4 },
      { name: '羽毛球2号', courtType: CourtType.BADMINTON, capacity: 4 },
      { name: '乒乓球1号', courtType: CourtType.TABLE_TENNIS, capacity: 2 },
    ];

    for (const c of courts) {
      const court = courtRepo.create({ ...c, venueId: venue.id });
      const saved = await courtRepo.save(court);

      const basePrice = c.courtType === CourtType.BASKETBALL ? 120 :
        c.courtType === CourtType.BADMINTON ? 80 : 50;

      for (let day = 0; day < 7; day++) {
        const isWeekend = day === 0 || day === 6;
        const multiplier = isWeekend ? 1.5 : 1;
        await pricingRepo.save(pricingRepo.create({
          courtId: saved.id,
          dayOfWeek: day,
          startTime: '08:00',
          endTime: '22:00',
          price: Math.round(basePrice * multiplier),
          memberPrice: Math.round(basePrice * multiplier * 0.8),
          isHoliday: false,
        }));
      }
    }
    console.log('✅ 示例场地和价格已创建');
  }
}
