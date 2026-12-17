FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py xml_cloner.py linter.py template_store.py build_sample_templates.py ./

RUN mkdir -p /app/templates /app/exports /app/sessions \
    && python build_sample_templates.py

EXPOSE 8003

CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8003"]
