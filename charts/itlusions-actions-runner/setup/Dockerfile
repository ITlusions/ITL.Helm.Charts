FROM python:3.15-slim

RUN useradd --uid 65532 --no-create-home app
WORKDIR /srv
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/app.py app/github_setup.py app/pages.py ./
USER 65532
EXPOSE 8080
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", "--no-control-socket", "app:create_app()"]
