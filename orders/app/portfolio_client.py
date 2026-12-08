import time

import grpc
from fastapi import HTTPException

from app import portfolio_pb2, portfolio_pb2_grpc
from app.config import PAUSE, PORTFOLIO_GRPC_ADDR, REMOTE_ATTEMPTS, REMOTE_TIMEOUT

# the gRPC call to portfolio: applies an order to cash and symbol positions


def apply_order(
    order_id: str,
    user_email: str,
    symbol: str,
    side: str,
    quantity: int,
    price: float,
) -> dict:
    request = portfolio_pb2.ApplyOrderRequest(
        order_id=order_id,
        user_email=user_email,
        symbol=symbol,
        side=side,
        quantity=quantity,
        price=price,
    )
    for attempt in range(1, REMOTE_ATTEMPTS + 1):
        try:
            with grpc.insecure_channel(PORTFOLIO_GRPC_ADDR) as channel:
                stub = portfolio_pb2_grpc.PortfolioServiceStub(channel)
                response = stub.ApplyOrder(request, timeout=REMOTE_TIMEOUT)
                return {
                    "applied": response.applied,
                    "reason": response.reason,
                    "cash": response.cash,
                    "position_quantity": response.position_quantity,
                }
        except grpc.RpcError as exc:
            if exc.code() in (grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.DEADLINE_EXCEEDED):
                if attempt == REMOTE_ATTEMPTS:
                    raise HTTPException(status_code=503, detail="portfolio unavailable")
                time.sleep(PAUSE * attempt)
                continue
            raise HTTPException(status_code=502, detail=f"portfolio error: {exc.details()}")
    raise HTTPException(status_code=503, detail="portfolio unavailable")