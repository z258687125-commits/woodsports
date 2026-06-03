import {
  Entity, PrimaryGeneratedColumn, Column, CreateDateColumn,
  UpdateDateColumn, ManyToOne, JoinColumn, OneToMany,
} from 'typeorm';
import { Venue } from '../venue/venue.entity';
import { CourtType, CourtStatus } from '../../common/constants/enums';
import { CourtPricing } from './court-pricing.entity';

@Entity('courts')
export class Court {
  @PrimaryGeneratedColumn()
  id: number;

  @Column({ type: 'int', comment: '所属场馆ID' })
  venueId: number;

  @ManyToOne(() => Venue, (venue) => venue.courts)
  @JoinColumn({ name: 'venueId' })
  venue: Venue;

  @Column({ length: 100, comment: '场地名称，如 "A场"、"1号场"' })
  name: string;

  @Column({ type: 'varchar', enum: CourtType, default: CourtType.OTHER, comment: '场地类型' })
  courtType: CourtType;

  @Column({ type: 'int', default: 1, comment: '该时段最大容纳人数' })
  capacity: number;

  @Column({ type: 'varchar', enum: CourtStatus, default: CourtStatus.AVAILABLE, comment: '场地状态' })
  status: CourtStatus;

  @Column({ type: 'text', nullable: true, comment: '场地图片URL' })
  images: string;

  @Column({ type: 'int', default: 0, comment: '排序' })
  sortOrder: number;

  @OneToMany(() => CourtPricing, (pricing) => pricing.court)
  pricings: CourtPricing[];

  @CreateDateColumn({ comment: '创建时间' })
  createdAt: Date;

  @UpdateDateColumn({ comment: '更新时间' })
  updatedAt: Date;
}
