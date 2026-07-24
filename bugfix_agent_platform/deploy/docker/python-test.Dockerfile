FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp

# Sandbox 禁止联网，因此测试依赖必须在构建阶段进入镜像。
RUN pip install --no-cache-dir pytest==9.1.1

WORKDIR /workspace
USER 65534:65534

