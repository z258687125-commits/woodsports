import {
  Entity, PrimaryGeneratedColumn, Column, CreateDateColumn,
  UpdateDateColumn, ManyToOne, JoinColumn,
} from 'typeorm';
import { User } from '../user/user.entity';
import { Court } from '../court/court.entity';
import { OrderStatus } from '../../common/constants/enums';

@Entity('orders')
export class Order {
  @PrimaryGeneratedColumn()
  id: number;

  @Column({ length: 32, unique: true, comment: '订单编号' })
  orderNo: string;

  @Column({ type: 'int', comment: '用户ID' })
  userId: number;

  @ManyToOne(() => User)
  @JoinColumn({ name: 'userId' })
  user: User;

  @Column({ type: 'int', comment: '场地ID' })
  courtId: number;

  @ManyToOne(() => Court)
  @JoinColumn({ name: 'courtId' })
  court: Court;

  @Column({ type: 'int', comment: '场馆ID（冗余，方便查询）' })
  venueId: number;

  @Column({ type: 'text', comment: '预订日期' })
  bookingDate: string;

  @Column({ length: 10, comment: '开始时间，如 14:00' })
  startTime: string;

  @Column({ length: 10, comment: '结束时间，如 15:00' })
  endTime: string;

  @Column({ type: 'int', default: 1, comment: '预订时长（小时）' })
  duration: number;

  @Column({ type: 'float', comment: '订单金额' })
  totalAmount: number;

  @Column({ type: 'float', default: 0, comment: '实付金额' })
  paidAmount: number;

  @Column({ type: 'varchar', enum: OrderStatus, default: OrderStatus.PENDING, comment: '订单状态' })
  status: OrderStatus;

  @Column({ length: 200, nullable: true, comment: '取消原因' })
  cancelReason: string;

  @Column({ type: 'text', nullable: true, comment: '备注' })
  remark: string;

  @CreateDateColumn({ comment: '创建时间' })
  createdAt: Date;

  @UpdateDateColumn({ comment: '更新时间' })
  updatedAt: Date;
}
