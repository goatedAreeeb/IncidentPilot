FROM python:3.12.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt && pip check
COPY __init__.py evidence.py guides.json catalog.py providers.py store.py investigate.py lab.py stage2/
USER 10001:10001
CMD ["python", "-m", "stage2.lab"]
