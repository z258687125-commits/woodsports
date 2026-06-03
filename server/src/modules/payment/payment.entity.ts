import {
  Entity, PrimaryGeneratedColumn, Column, CreateDateColumn,
  UpdateDateColumn, ManyToOne, JoinColumn,
} from 'typeorm';
import { User } from '../user/user.entity';
import { Order } from '../booking/order.entity';
import { PaymentMethod, PaymentStatus } from '../../common/constants/enums';

@Entity('payments')
export class Payment {
  @PrimaryGeneratedColumn()
  id: number;

  @Column({ length: 32, unique: true, comment: '支付流水号' })
  paymentNo: string;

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

  @Column({ type: 'float', comment: '支付金额' })
  amount: number;

  @Column({ type: 'varchar', enum: PaymentMethod, comment: '支付方式' })
  paymentMethod: PaymentMethod;

  @Column({ type: 'varchar', enum: PaymentStatus, default: PaymentStatus.PENDING })
  status: PaymentStatus;

  @Column({ length: 200, nullable: true, comment: '第三方交易号' })
  transactionId: string;

  @Column({ type: 'text', nullable: true, comment: '备注' })
  remark: string;

  @CreateDateColumn({ comment: '支付时间' })
  createdAt: Date;

  @UpdateDateColumn()
  updatedAt: Date;
}
