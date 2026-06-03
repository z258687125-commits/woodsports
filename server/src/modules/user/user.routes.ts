import { Router } from 'express';
import { UserController } from './user.controller';
import { authMiddleware, roleGuard } from '../../common/middleware/auth';
import { UserRole } from '../../common/constants/enums';

const router = Router();
const ctrl = new UserController();

router.get('/', authMiddleware, roleGuard(UserRole.SUPER_ADMIN, UserRole.ADMIN), (req, res) => ctrl.list(req, res));
router.get('/my-memberships', authMiddleware, (req, res) => ctrl.myMemberships(req, res));
router.get('/:id', authMiddleware, (req, res) => ctrl.detail(req, res));
router.put('/:id', authMiddleware, roleGuard(UserRole.SUPER_ADMIN, UserRole.ADMIN), (req, res) => ctrl.update(req, res));
router.patch('/:id/toggle', authMiddleware, roleGuard(UserRole.SUPER_ADMIN, UserRole.ADMIN), (req, res) => ctrl.toggleStatus(req, res));

export default router;
