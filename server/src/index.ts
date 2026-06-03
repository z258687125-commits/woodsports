import 'reflect-metadata';
import app from './app';
import { config } from './config';
import { AppDataSource } from './config/database';

async function bootstrap() {
  try {
    // 连接数据库
    await AppDataSource.initialize();
    console.log('✅ 数据库连接成功');

    // 填充种子数据
    const { seed } = await import('./database/seeds/seed');
    await seed();

    // 启动服务
    app.listen(config.port, () => {
      console.log(`🏟️  Woodsport 球馆管理系统已启动`);
      console.log(`📍 地址: http://localhost:${config.port}`);
      console.log(`🌍 环境: ${config.nodeEnv}`);
      console.log(`🔑 健康检查: http://localhost:${config.port}/api/health`);
    });
  } catch (error) {
    console.error('❌ 启动失败:', error);
    process.exit(1);
  }
}

bootstrap();
