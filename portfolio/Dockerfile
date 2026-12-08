FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY proto ./proto
COPY app ./app

RUN python -m grpc_tools.protoc \
    -I./proto \
    --python_out=./app \
    --grpc_python_out=./app \
    ./proto/portfolio.proto \
    && sed -i 's/^import portfolio_pb2/from app import portfolio_pb2/' ./app/portfolio_pb2_grpc.py

EXPOSE 8003 50051

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003"]