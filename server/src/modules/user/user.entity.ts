import {
  Entity, PrimaryGeneratedColumn, Column, CreateDateColumn, UpdateDateColumn,
} from 'typeorm';
import { UserRole, Gender } from '../../common/constants/enums';

@Entity('users')
export class User {
  @PrimaryGeneratedColumn()
  id: number;

  @Column({ length: 50, unique: true, comment: '用户名/登录账号' })
  username: string;

  @Column({ length: 200, comment: '密码哈希' })
  password: string;

  @Column({ length: 50, nullable: true, comment: '昵称/姓名' })
  nickname: string;

  @Column({ length: 100, nullable: true, comment: '头像URL' })
  avatar: string;

  @Column({ length: 20, nullable: true, comment: '手机号' })
  phone: string;

  @Column({ length: 50, nullable: true, comment: '邮箱' })
  email: string;

  @Column({ type: 'varchar', enum: Gender, default: Gender.UNKNOWN, comment: '性别' })
  gender: Gender;

  @Column({ type: 'varchar', enum: UserRole, default: UserRole.MEMBER, comment: '角色' })
  role: UserRole;

  @Column({ type: 'int', nullable: true, comment: '所属场馆ID（员工/教练关联）' })
  venueId: number;

  @Column({ length: 50, nullable: true, comment: '微信openid' })
  wechatOpenId: string;

  @Column({ length: 200, nullable: true, comment: '微信unionid' })
  wechatUnionId: string;

  @Column({ type: 'boolean', default: 1, comment: '1启用 0禁用' })
  enabled: boolean;

  @Column({ type: 'int', default: 0, comment: '会员积分' })
  points: number;

  @CreateDateColumn({ comment: '注册时间' })
  createdAt: Date;

  @UpdateDateColumn({ comment: '更新时间' })
  updatedAt: Date;
}
