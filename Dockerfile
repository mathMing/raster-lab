FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=7867 HOST=0.0.0.0
WORKDIR /srv/lab
ARG WITH_MODELS=0
COPY requirements*.txt ./
RUN if [ "$WITH_MODELS" = "1" ]; then \
      pip install --no-cache-dir -r requirements-model.txt ; \
    else pip install --no-cache-dir -r requirements.txt ; fi
COPY app.py course_model.py rag.py evidence.py agent.py coach.py lab.py evaluate.py eval_cases.json experiments.json ./
COPY data ./data
COPY static ./static
USER 10001:10001
EXPOSE 7867
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/health', timeout=3)"
CMD ["python","app.py"]
