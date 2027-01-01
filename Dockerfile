FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY cryptobot.py market_data.py paper.py portfolio.py quotes.py signals.py ./
USER nobody
CMD ["python", "cryptobot.py"]
