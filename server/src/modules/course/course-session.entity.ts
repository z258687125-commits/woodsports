import {
  Entity, PrimaryGeneratedColumn, Column, CreateDateColumn,
  UpdateDateColumn, ManyToOne, JoinColumn,
} from 'typeorm';
import { CourseDef } from './course-def.entity';
import { Coach } from '../coach/coach.entity';
import { Court } from '../court/court.entity';

@Entity('course_sessions')
export class CourseSession {
  @PrimaryGeneratedColumn()
  id: number;

  @Column({ type: 'int', comment: '课程定义ID' })
  courseId: number;

  @ManyToOne(() => CourseDef)
  @JoinColumn({ name: 'courseId' })
  course: CourseDef;

  @Column({ type: 'int', nullable: true, comment: '教练ID' })
  coachId: number;

  @ManyToOne(() => Coach, { nullable: true })
  @JoinColumn({ name: 'coachId' })
  coach: Coach;

  @Column({ type: 'int', nullable: true, comment: '关联场地ID' })
  courtId: number;

  @ManyToOne(() => Court, { nullable: true })
  @JoinColumn({ name: 'courtId' })
  court: Court;

  @Column({ type: 'text', comment: '上课日期' })
  sessionDate: string;

  @Column({ length: 10, comment: '开始时间' })
  startTime: string;

  @Column({ length: 10, comment: '结束时间' })
  endTime: string;

  @Column({ type: 'int', default: 0, comment: '已约人数' })
  bookedCount: number;

  @Column({ type: 'int', comment: '最大人数' })
  maxCapacity: number;

  @Column({ type: 'boolean', default: 1, comment: '1正常 0取消' })
  active: boolean;

  @CreateDateColumn()
  createdAt: Date;

  @UpdateDateColumn()
  updatedAt: Date;
}
