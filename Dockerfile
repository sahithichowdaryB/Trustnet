FROM python:3.15-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TRUSTNET_HOST=0.0.0.0 PORT=8000
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY trustnet ./trustnet
RUN useradd --no-create-home trustnet
USER trustnet
EXPOSE 8000
# The password is given when the container starts. It is never part of the image.
CMD ["python", "-m", "trustnet.web"]
