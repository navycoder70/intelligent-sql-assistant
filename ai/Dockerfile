FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home analyst && chown analyst /app
COPY main.py conversation.py .
USER analyst
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8200"]
