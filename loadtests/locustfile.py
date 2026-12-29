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
        account = next(accounts) % 20
        self.client.post("/api/auth/login", json={
            "email": f"load{account}@example.test", "password": os.environ["LOADTEST_PASSWORD"],
        }).raise_for_status()
        self.documents = deque()
        with pymupdf.open() as document:
            document.new_page().insert_text((72, 72), "Synthetic motor policy. Roadside assistance limit THB 2500.")
            self.original = document.tobytes()
        # A short random workload can otherwise skip deletes entirely.
        self.exercise_mutations = account == 0

    @task(8)
    def ask(self):
        if self.exercise_mutations:
            self.exercise_mutations = False
            self.upload()
            self.delete()
        with self.client.post("/api/chat", name="/api/chat", catch_response=True, json={
            "question": "What is the roadside assistance limit?",
        }) as response:
            if "PRIVATE-LOAD-MARKER" in response.text:
                response.failure("Unauthorized disclosure")
            elif "event: error" in response.text or "event: done" not in response.text:
                response.failure("Safe provider or stream error")
            elif "The limit is THB 2500. [[S1]]" not in response.text or "event: sources" not in response.text:
                response.failure("Missing synthetic answer or citation")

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
