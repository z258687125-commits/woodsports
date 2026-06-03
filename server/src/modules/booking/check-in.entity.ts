import {
  Entity, PrimaryGeneratedColumn, Column, CreateDateColumn,
  ManyToOne, JoinColumn,
} from 'typeorm';
import { User } from '../user/user.entity';
import { Order } from './order.entity';

@Entity('check_ins')
export class CheckIn {
  @PrimaryGeneratedColumn()
  id: number;

  @Column({ type: 'int', comment: '用户ID' })
  userId: number;

  @ManyToOne(() => User)
  @JoinColumn({ name: 'userId' })
  user: User;

  @Column({ type: 'int', nullable: true, comment: '关联订单ID' })
  orderId: number;

  @ManyToOne(() => Order, { nullable: true })
  @JoinColumn({ name: 'orderId' })
  order: Order;

  @Column({ type: 'int', comment: '场地ID' })
  courtId: number;

  @Column({ type: 'int', comment: '场馆ID' })
  venueId: number;

  @Column({ type: 'text', comment: '签到时间' })
  checkInTime: Date;

  @Column({ type: 'text', nullable: true, comment: '签退时间' })
  checkOutTime: Date;

  @Column({ length: 50, nullable: true, comment: '入场方式: face/wechat/code/staff' })
  entryMethod: string;

  @CreateDateColumn({ comment: '创建时间' })
  createdAt: Date;
}
