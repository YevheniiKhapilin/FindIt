FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install --no-cache-dir --index-url ${TORCH_INDEX} torch==2.16.0 torchvision==0.29.2 && pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python scripts/models.py && useradd --create-home findit
USER findit
CMD ["python", "tests/tls.py"]
