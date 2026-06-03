import { Router } from 'express';
import { BookingController } from './booking.controller';
import { authMiddleware, roleGuard } from '../../common/middleware/auth';
import { UserRole } from '../../common/constants/enums';

const router = Router();
const ctrl = new BookingController();

router.get('/slots', (req, res) => ctrl.availableSlots(req, res));
router.post('/', authMiddleware, (req, res) => ctrl.create(req, res));
router.get('/my', authMiddleware, (req, res) => ctrl.myOrders(req, res));
router.post('/:id/cancel', authMiddleware, (req, res) => ctrl.cancel(req, res));
router.get('/all', authMiddleware, roleGuard(UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.STAFF), (req, res) => ctrl.allOrders(req, res));

export default router;
