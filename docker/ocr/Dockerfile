# Tesseract com o idioma português, para ler matrículas em PDF escaneado.
# Uso: docker build -t radar-ocr docker/ocr
#      RADAR_OCR_COMANDO=docker run --rm -i radar-ocr tesseract
FROM debian:stable-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-por \
    && rm -rf /var/lib/apt/lists/*
ENTRYPOINT []
