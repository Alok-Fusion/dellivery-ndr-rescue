import asyncio
from datetime import datetime

import pytest

from app import config, db
from app.agent import Agent
from tests.fake_tms import FakeTms

MONDAY = datetime(2026, 12, 21, 10, 0, tzinfo=config.IST)


async def no_sleep(_):
    return None


def ndr(i=1, reason="CUSTOMER_NOT_REACHABLE", lang="en", brand="Plum", city="Mumbai", phone=None):
    return {"ndr_id": f"NDRT{i:04d}", "awb": f"AWBT{i:05d}", "brand": brand, "reason_code": reason,
            "courier_remark": "", "attempt_no": 1, "attempted_at": "", "payment_mode": "COD", "cod_amount": 499,
            "customer": {"name": "Ravi Kumar", "phone": phone or f"98{i:08d}", "preferred_language": lang},
            "address": {"line1": "12, Old Road", "city": city, "pincode": "400013"},
            "items": [{"sku": "S", "name": "Kurta", "qty": 1}]}


@pytest.fixture
def env():
    config.set_clock(MONDAY)
    config.TMS_RATE_PER_MIN = 10**6
    db.connect(":memory:")
    tms = FakeTms(today=MONDAY.date())
    agent = Agent(transport=tms.transport, sleep=no_sleep)
    yield agent, tms
    config.set_clock(None)

