import {
  Entity, PrimaryGeneratedColumn, Column, CreateDateColumn,
  UpdateDateColumn, ManyToOne, JoinColumn,
} from 'typeorm';
import { Venue } from '../venue/venue.entity';
import { CourtType } from '../../common/constants/enums';

@Entity('course_defs')
export class CourseDef {
  @PrimaryGeneratedColumn()
  id: number;

  @Column({ type: 'int', comment: '场馆ID' })
  venueId: number;

  @ManyToOne(() => Venue)
  @JoinColumn({ name: 'venueId' })
  venue: Venue;

  @Column({ length: 100, comment: '课程名称' })
  name: string;

  @Column({ type: 'varchar', enum: CourtType, nullable: true, comment: '适用场地类型' })
  courtType: CourtType;

  @Column({ type: 'text', nullable: true, comment: '课程封面图' })
  coverImage: string;

  @Column({ type: 'text', nullable: true, comment: '课程描述' })
  description: string;

  @Column({ type: 'int', default: 10, comment: '最大人数' })
  maxCapacity: number;

  @Column({ type: 'int', default: 1, comment: '最小开班人数' })
  minCapacity: number;

  @Column({ type: 'int', default: 60, comment: '课程时长(分钟)' })
  duration: number;

  @Column({ type: 'float', default: 0, comment: '标准价格' })
  price: number;

  @Column({ type: 'float', default: 0, comment: '会员价格' })
  memberPrice: number;

  @Column({ type: 'boolean', default: 1 })
  enabled: boolean;

  @CreateDateColumn()
  createdAt: Date;

  @UpdateDateColumn()
  updatedAt: Date;
}
