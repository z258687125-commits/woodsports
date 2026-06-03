import { Router } from 'express';
import { VenueController } from './venue.controller';
import { authMiddleware, roleGuard } from '../../common/middleware/auth';
import { UserRole } from '../../common/constants/enums';

const router = Router();
const ctrl = new VenueController();

router.get('/', (req, res) => ctrl.list(req, res));
router.get('/:id', (req, res) => ctrl.detail(req, res));
router.post('/', authMiddleware, roleGuard(UserRole.SUPER_ADMIN, UserRole.ADMIN), (req, res) => ctrl.create(req, res));
router.put('/:id', authMiddleware, roleGuard(UserRole.SUPER_ADMIN, UserRole.ADMIN), (req, res) => ctrl.update(req, res));
router.delete('/:id', authMiddleware, roleGuard(UserRole.SUPER_ADMIN, UserRole.ADMIN), (req, res) => ctrl.remove(req, res));

export default router;
