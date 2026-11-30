import os
import threading
from contextlib import asynccontextmanager

import ctranslate2
import sentencepiece as spm
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel


MODEL_DIR = os.getenv("MODEL_DIR", "/models/opus-mt-en-ru")

_translator = None
_src_sp = None
_tgt_sp = None
_lock = threading.Lock()


@asynccontextmanager
async def lifespan(_app):
    global _translator, _src_sp, _tgt_sp
    _translator = ctranslate2.Translator(
        MODEL_DIR, device="cpu", compute_type="int8"
    )
    _src_sp = spm.SentencePieceProcessor(
        model_file=os.path.join(MODEL_DIR, "source.spm")
    )
    _tgt_sp = spm.SentencePieceProcessor(
        model_file=os.path.join(MODEL_DIR, "target.spm")
    )
    yield
    _translator = None


app = FastAPI(lifespan=lifespan)


class TranslateIn(BaseModel):
    texts: list[str] = []


class TranslateOut(BaseModel):
    translations: list[str] = []


@app.get("/health")
def health():
    return {"status": "ok", "loaded": _translator is not None}


@app.post("/translate", response_model=TranslateOut)
def translate(payload: TranslateIn):
    texts = list(payload.texts)
    if not texts:
        return TranslateOut(translations=[])
    if len(texts) > 256:
        raise HTTPException(status_code=400, detail="too many texts")
    if _translator is None:
        raise HTTPException(status_code=503, detail="model is not loaded")

    batch = [
        _src_sp.encode(text, out_type=str) + ["</s>"]
        for text in texts
    ]
    with _lock:
        results = _translator.translate_batch(
            batch, beam_size=4, max_batch_size=64, max_decoding_length=512
        )

    translations = []
    for result in results:
        tokens = result.hypotheses[0]
        if tokens and tokens[-1] in ("</s>", "<pad>"):
            tokens = tokens[:-1]
        translations.append(_tgt_sp.decode(tokens).strip())
    return TranslateOut(translations=translations)
