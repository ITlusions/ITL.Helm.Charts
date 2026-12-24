FROM python:3.12-slim

RUN useradd --uid 65532 --no-create-home app
WORKDIR /srv
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/app.py .
COPY setup.html /srv/setup/setup.html
ENV SETUP_PAGE_PATH=/srv/setup/setup.html
USER 65532
EXPOSE 8080
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", "app:create_app()"]
