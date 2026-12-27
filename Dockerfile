FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home gsc && mkdir /data && chown gsc /data
USER gsc
ENV GSC_DB=/data/gsc.db
CMD ["uvicorn", "portal.api:api", "--host", "0.0.0.0", "--port", "8080"]
