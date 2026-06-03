import {
  Entity, PrimaryGeneratedColumn, Column, CreateDateColumn,
  UpdateDateColumn, OneToMany,
} from 'typeorm';
import { Court } from '../court/court.entity';

@Entity('venues')
export class Venue {
  @PrimaryGeneratedColumn()
  id: number;

  @Column({ length: 100, comment: '场馆名称' })
  name: string;

  @Column({ length: 200, nullable: true, comment: '场馆地址' })
  address: string;

  @Column({ length: 20, nullable: true, comment: '联系电话' })
  phone: string;

  @Column({ length: 500, nullable: true, comment: '场馆图片URL' })
  coverImage: string;

  @Column({ type: 'text', nullable: true, comment: '场馆介绍' })
  description: string;

  @Column({ length: 50, nullable: true, comment: '营业时间起，如 08:00' })
  openTime: string;

  @Column({ length: 50, nullable: true, comment: '营业时间止，如 22:00' })
  closeTime: string;

  @Column({ type: 'float', nullable: true, comment: '纬度' })
  latitude: number;

  @Column({ type: 'float', nullable: true, comment: '经度' })
  longitude: number;

  @Column({ type: 'boolean', default: 1, comment: '1启用 0禁用' })
  enabled: boolean;

  @OneToMany(() => Court, (court) => court.venue)
  courts: Court[];

  @CreateDateColumn({ comment: '创建时间' })
  createdAt: Date;

  @UpdateDateColumn({ comment: '更新时间' })
  updatedAt: Date;
}
