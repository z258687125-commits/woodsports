import { AppDataSource } from '../../config/database';
import { Court } from './court.entity';
import { CourtPricing } from './court-pricing.entity';
import { CourtStatus } from '../../common/constants/enums';

const repo = () => AppDataSource.getRepository(Court);
const pricingRepo = () => AppDataSource.getRepository(CourtPricing);

export class CourtService {
  async findByVenue(venueId: number) {
    return repo().find({ where: { venueId }, relations: { pricings: true }, order: { sortOrder: 'ASC' } });
  }

  async findById(id: number) {
    return repo().findOne({ where: { id }, relations: { pricings: true } });
  }

  async create(data: Partial<Court>) {
    const court = repo().create(data);
    return repo().save(court);
  }

  async update(id: number, data: Partial<Court>) {
    await repo().update(id, data);
    return this.findById(id);
  }

  async remove(id: number) {
    await repo().update(id, { status: CourtStatus.CLOSED });
    return { id };
  }

  // 价格规则
  async setPricing(courtId: number, pricings: Partial<CourtPricing>[]) {
    await pricingRepo().delete({ courtId });
    const entities = pricings.map(p => pricingRepo().create({ ...p, courtId }));
    return pricingRepo().save(entities);
  }

  async getPricings(courtId: number) {
    return pricingRepo().find({ where: { courtId }, order: { dayOfWeek: 'ASC', startTime: 'ASC' } });
  }
}
