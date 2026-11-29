"""Mount the repair intake, stock, estimates and witnessed handoff."""
from fastapi import APIRouter

from domain import calibration, coupons, intake, matches, reservations, stock, witnesses

router = APIRouter()
for module in (intake, stock, coupons, calibration, matches, reservations, witnesses):
    router.include_router(module.router)
