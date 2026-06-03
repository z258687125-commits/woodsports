import express from 'express';
import cors from 'cors';
import { requestLogger } from './common/middleware/logger';
import { errorHandler, notFoundHandler } from './common/middleware/error';

const app = express();

// 基础中间件
app.use(cors());
app.use(express.json());
app.use(express.urlencoded({ extended: true }));
app.use(requestLogger);

// 静态文件（上传的图片等）
app.use('/uploads', express.static('uploads'));

// 健康检查
app.get('/api/health', (_req, res) => {
  res.json({ status: 'ok', timestamp: new Date().toISOString() });
});

// 路由挂载
import authRoutes from './modules/auth/auth.routes';
import venueRoutes from './modules/venue/venue.routes';
import courtRoutes from './modules/court/court.routes';
import bookingRoutes from './modules/booking/booking.routes';
import userRoutes from './modules/user/user.routes';

app.use('/api/auth', authRoutes);
app.use('/api/venues', venueRoutes);
app.use('/api/venues/:venueId/courts', courtRoutes);
app.use('/api/bookings', bookingRoutes);
app.use('/api/users', userRoutes);

// 404 & 错误处理
app.use(notFoundHandler);
app.use(errorHandler);

export default app;
