from __future__ import annotations

import os

from fastapi import APIRouter, Header, HTTPException

from app.nlp.ner import NLPModels
from app.nlp.temporal import extract_times
from app.schemas import EnrichRequest, EnrichResponse, Mention

router = APIRouter(prefix="/nlp", tags=["nlp"])
models = NLPModels()


@router.post("/enrich", response_model=EnrichResponse)
def enrich(request: EnrichRequest, x_internal_secret: str | None = Header(default=None)) -> EnrichResponse:
    _authorize(x_internal_secret)
    mentions = []
    times = []
    for chunk in request.chunks:
        for mention in models.extract(chunk.text, chunk.textEn):
            mentions.append(Mention(chunkId=chunk.id, text=mention.text, label=mention.label, start=mention.start, end=mention.end, confidence=mention.confidence, normalized=mention.normalized, source=mention.source))
        times.extend(extract_times(chunk.id, chunk.text, chunk.refTime, chunk.locale, request.timezone))
    return EnrichResponse(mentions=mentions, times=times, warnings=list(models.warnings))


def _authorize(value: str | None) -> None:
    expected = os.getenv("INTERNAL_SECRET")
    if expected and value != expected:
        raise HTTPException(401, "Invalid internal service credential")
