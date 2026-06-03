import {
  Entity, PrimaryGeneratedColumn, Column, CreateDateColumn,
  UpdateDateColumn, ManyToOne, JoinColumn,
} from 'typeorm';
import { Venue } from '../venue/venue.entity';
import { Gender } from '../../common/constants/enums';

@Entity('coaches')
export class Coach {
  @PrimaryGeneratedColumn()
  id: number;

  @Column({ type: 'int', nullable: true, comment: '关联用户ID' })
  userId: number;

  @Column({ length: 50, comment: '教练姓名' })
  name: string;

  @Column({ length: 100, nullable: true, comment: '头像' })
  avatar: string;

  @Column({ length: 20, nullable: true, comment: '手机号' })
  phone: string;

  @Column({ type: 'varchar', enum: Gender, default: Gender.UNKNOWN })
  gender: Gender;

  @Column({ type: 'int', comment: '所属场馆ID' })
  venueId: number;

  @ManyToOne(() => Venue)
  @JoinColumn({ name: 'venueId' })
  venue: Venue;

  @Column({ type: 'text', nullable: true, comment: '教练简介' })
  introduction: string;

  @Column({ type: 'text', nullable: true, comment: '擅长领域,逗号分隔' })
  specialties: string;

  @Column({ type: 'float', default: 0, comment: '课时费' })
  hourlyRate: number;

  @Column({ type: 'boolean', default: 1 })
  active: boolean;

  @Column({ type: 'int', default: 0 })
  sortOrder: number;

  @CreateDateColumn()
  createdAt: Date;

  @UpdateDateColumn()
  updatedAt: Date;
}
