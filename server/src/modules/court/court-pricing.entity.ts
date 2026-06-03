import {
  Entity, PrimaryGeneratedColumn, Column, CreateDateColumn,
  UpdateDateColumn, ManyToOne, JoinColumn,
} from 'typeorm';
import { Court } from './court.entity';

@Entity('court_pricings')
export class CourtPricing {
  @PrimaryGeneratedColumn()
  id: number;

  @Column({ type: 'int', comment: '场地ID' })
  courtId: number;

  @ManyToOne(() => Court, (court) => court.pricings)
  @JoinColumn({ name: 'courtId' })
  court: Court;

  @Column({ type: 'int', comment: '星期几 0周日 1-6周一至周六' })
  dayOfWeek: number;

  @Column({ length: 10, comment: '开始时间，如 08:00' })
  startTime: string;

  @Column({ length: 10, comment: '结束时间，如 12:00' })
  endTime: string;

  @Column({ type: 'float', comment: '标准价格（元/小时）' })
  price: number;

  @Column({ type: 'float', default: 0, comment: '会员价格' })
  memberPrice: number;

  @Column({ type: 'boolean', default: 0, comment: '是否节假日价格 1是 0否' })
  isHoliday: boolean;

  @CreateDateColumn({ comment: '创建时间' })
  createdAt: Date;

  @UpdateDateColumn({ comment: '更新时间' })
  updatedAt: Date;
}
