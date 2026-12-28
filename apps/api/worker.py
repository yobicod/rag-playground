from celery import Celery

from .config import Settings

settings = Settings()
app = Celery("policy_rag", broker=settings.redis_url)
app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    worker_concurrency=settings.ingestion_concurrency_limit,
    task_soft_time_limit=480,
    task_time_limit=510,
)


@app.task(name="documents.process")
def process_document(event_id: str, document_id: str, version: int):
    import asyncio

    from .jobs import run_job

    asyncio.run(run_job(event_id, document_id, version))
