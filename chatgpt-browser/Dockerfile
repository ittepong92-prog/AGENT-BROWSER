FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
COPY requirements.txt .
RUN pip install --timeout 120 --retries 6 --no-cache-dir -r requirements.txt && PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT=120000 playwright install --with-deps --only-shell chromium
COPY server.py desktop.py ./
RUN useradd --create-home browser
USER browser
CMD ["python", "server.py"]
