"""Synthetic mixed traffic. For sustained runs use only an explicitly mocked test stack."""

import io
from itertools import count
import os
from collections import deque

import pymupdf
from locust import HttpUser, constant_throughput, task


accounts = count()


class LibraryUser(HttpUser):
    wait_time = constant_throughput(0.125)

    def on_start(self):
        origin = os.environ["LOADTEST_ORIGIN"]
        if os.environ.get("LOADTEST_MOCK_STACK") != "1":
            raise RuntimeError("Sustained tests require an explicitly mocked test stack")
        self.client.headers["Origin"] = origin
        self.client.post("/api/auth/login", json={
            "email": f"load{next(accounts) % 20}@example.test", "password": os.environ["LOADTEST_PASSWORD"],
        }).raise_for_status()
        self.documents = deque()
        with pymupdf.open() as document:
            document.new_page().insert_text((72, 72), "Synthetic motor policy. Roadside assistance limit THB 2500.")
            self.original = document.tobytes()

    @task(8)
    def ask(self):
        with self.client.post("/api/chat", name="/api/chat", catch_response=True, json={
            "question": "What is the roadside assistance limit?",
        }) as response:
            if "PRIVATE-LOAD-MARKER" in response.text:
                response.failure("Unauthorized disclosure")
            elif "event: error" in response.text or "event: done" not in response.text:
                response.failure("Safe provider or stream error")

    @task(1)
    def upload(self):
        result = self.client.post("/api/documents", data={"external_processing_acknowledged": "true"},
                                  files={"file": ("load.pdf", io.BytesIO(self.original), "application/pdf")})
        if result.status_code == 202:
            self.documents.append(result.json()["document_id"])

    @task(1)
    def delete(self):
        if self.documents:
            self.client.delete(f"/api/documents/{self.documents.popleft()}", name="/api/documents/[id]")
