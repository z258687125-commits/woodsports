import { AppDataSource } from '../../config/database';
import { Venue } from './venue.entity';

const repo = () => AppDataSource.getRepository(Venue);

export class VenueService {
  async findAll() {
    return repo().find({ order: { createdAt: 'DESC' } });
  }

  async findById(id: number) {
    return repo().findOne({ where: { id } });
  }

  async create(data: Partial<Venue>) {
    const venue = repo().create(data);
    return repo().save(venue);
  }

  async update(id: number, data: Partial<Venue>) {
    await repo().update(id, data);
    return this.findById(id);
  }

  async remove(id: number) {
    await repo().update(id, { enabled: false });
    return { id };
  }
}
