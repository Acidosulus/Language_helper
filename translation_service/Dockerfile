# Build stage: convert Helsinki-NLP/opus-mt-en-ru to CTranslate2 int8.
FROM python:3.11-slim AS build

RUN pip install --no-cache-dir --upgrade pip
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir "transformers>=4.40,<5" "sentencepiece>=0.2,<0.3" "ctranslate2>=4.0,<5"

RUN ct2-transformers-converter \
      --model Helsinki-NLP/opus-mt-en-ru \
      --output_dir /models/opus-mt-en-ru \
      --quantization int8 \
      --copy_files source.spm target.spm

# Runtime stage: only inference dependencies + converted model.
FROM python:3.11-slim

WORKDIR /app
COPY translation_service/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY translation_service/app.py /app/app.py
COPY --from=build /models /models

ENV MODEL_DIR=/models/opus-mt-en-ru
EXPOSE 8000

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
