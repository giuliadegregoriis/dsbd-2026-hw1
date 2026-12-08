import asyncio
import grpc

from app import portfolio_pb2, portfolio_pb2_grpc
from app.db import SessionLocal
from app.service import apply_order_tx


class PortfolioServicer(portfolio_pb2_grpc.PortfolioServiceServicer):
    async def ApplyOrder(self, request, context):
        if not request.order_id.strip():
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "order_id is required")
        if not request.user_email.strip():
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "user_email is required")
        if not request.symbol.strip():
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "symbol is required")
        if request.quantity <= 0:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "quantity must be positive")
        if request.price <= 0:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "price must be positive")

        def _run_tx():
            with SessionLocal() as session:
                return apply_order_tx(
                    session=session,
                    order_id=request.order_id,
                    user_email=request.user_email,
                    symbol=request.symbol,
                    side=request.side,
                    quantity=request.quantity,
                    price=request.price,
                )

        result = await asyncio.to_thread(_run_tx)
        return portfolio_pb2.ApplyOrderResponse(
            applied=result.applied,
            reason=result.reason,
            cash=result.cash_after,
            position_quantity=result.position_quantity_after,
        )


def create_grpc_server(port: int) -> grpc.aio.Server:
    server = grpc.aio.server()
    portfolio_pb2_grpc.add_PortfolioServiceServicer_to_server(
        PortfolioServicer(),
        server,
    )
    server.add_insecure_port(f"[::]:{port}")
    return server