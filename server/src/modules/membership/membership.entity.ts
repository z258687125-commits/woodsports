import {
  Entity, PrimaryGeneratedColumn, Column, CreateDateColumn,
  UpdateDateColumn, ManyToOne, JoinColumn,
} from 'typeorm';
import { User } from '../user/user.entity';
import { MembershipType } from '../../common/constants/enums';

@Entity('memberships')
export class Membership {
  @PrimaryGeneratedColumn()
  id: number;

  @Column({ type: 'int', comment: '用户ID' })
  userId: number;

  @ManyToOne(() => User)
  @JoinColumn({ name: 'userId' })
  user: User;

  @Column({ type: 'varchar', enum: MembershipType, comment: '卡类型' })
  cardType: MembershipType;

  @Column({ length: 100, comment: '卡名称，如 "20次卡"、"月度畅打卡"' })
  cardName: string;

  @Column({ type: 'int', default: 0, comment: '总次数（次卡）' })
  totalCount: number;

  @Column({ type: 'int', default: 0, comment: '剩余次数（次卡）' })
  remainCount: number;

  @Column({ type: 'float', default: 0, comment: '储值余额（储值卡）' })
  balance: number;

  @Column({ type: 'text', nullable: true, comment: '有效期起' })
  validFrom: string;

  @Column({ type: 'text', nullable: true, comment: '有效期止' })
  validTo: string;

  @Column({ type: 'boolean', default: 1, comment: '1有效 0已过期/已用完' })
  active: boolean;

  @Column({ type: 'float', default: 0, comment: '购买金额' })
  purchaseAmount: number;

  @Column({ type: 'text', nullable: true, comment: '备注' })
  remark: string;

  @CreateDateColumn({ comment: '购买时间' })
  createdAt: Date;

  @UpdateDateColumn({ comment: '更新时间' })
  updatedAt: Date;
}
