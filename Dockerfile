FROM python:3.13-slim
WORKDIR /app
COPY lock.txt .
RUN pip install --no-cache-dir -r lock.txt
COPY *.py *.sql ./
COPY ui/out ./ui/out
USER 65534
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8765"]
