import { Router } from 'express';
import { CourtController } from './court.controller';
import { authMiddleware, roleGuard } from '../../common/middleware/auth';
import { UserRole } from '../../common/constants/enums';

const router = Router({ mergeParams: true });
const ctrl = new CourtController();

router.get('/', (req, res) => ctrl.list(req, res));
router.get('/:id', (req, res) => ctrl.detail(req, res));
router.post('/', authMiddleware, roleGuard(UserRole.SUPER_ADMIN, UserRole.ADMIN), (req, res) => ctrl.create(req, res));
router.put('/:id', authMiddleware, roleGuard(UserRole.SUPER_ADMIN, UserRole.ADMIN), (req, res) => ctrl.update(req, res));
router.delete('/:id', authMiddleware, roleGuard(UserRole.SUPER_ADMIN, UserRole.ADMIN), (req, res) => ctrl.remove(req, res));
router.post('/:id/pricing', authMiddleware, roleGuard(UserRole.SUPER_ADMIN, UserRole.ADMIN), (req, res) => ctrl.setPricing(req, res));
router.get('/:id/pricing', (req, res) => ctrl.getPricings(req, res));

export default router;
