# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ./src ./src
ENV PYTHONPATH=/app
EXPOSE 8020
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8020"]
