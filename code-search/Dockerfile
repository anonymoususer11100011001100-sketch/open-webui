# 📄 Filename: code-search/Dockerfile
# -- Build a minimal Python API that talks to Chroma + Ollama
FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install system deps (faster wheels + certs)
RUN apt-get update && apt-get install -y --no-install-recommends build-essential curl ca-certificates && rm -rf /var/lib/apt/lists/*


COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py /app/

EXPOSE 7001
CMD ["uvicorn", "app:api", "--host", "0.0.0.0", "--port", "7001"]