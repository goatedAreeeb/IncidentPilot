FROM python:3.12.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir --only-binary=:all: -c constraints.txt -r requirements.txt && pip check
COPY __init__.py evidence.py guides.json providers.py store.py investigate.py runtime.py waits.py stage2/
USER 10001:10001
CMD ["python", "-m", "uvicorn", "stage2.runtime:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log", "--no-proxy-headers", "--ws", "none", "--limit-concurrency", "8"]

FROM runtime AS agentcore
ADD --chmod=0444 https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem /app/rds-ca.pem
ENV PILOT_RUNTIME=agentcore
EXPOSE 8080

FROM runtime AS lab
COPY catalog.py checkout.py lab.py paths.py spans.py retrieval_eval.py test_runtime.py test_spans.py stage2/
COPY trace_review.py triage.py trace_guides.json stage2/
COPY outage_check.py decision_eval.py stage2/
