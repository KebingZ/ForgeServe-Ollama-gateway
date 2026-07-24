from __future__ import annotations

import os

from locust import HttpUser, between, task


class ChatUser(HttpUser):
    wait_time = between(0.5, 2.0)

    def on_start(self) -> None:
        self.api_key = os.environ["FORGESERVE_API_KEY"]

    @task(4)
    def streaming_chat(self) -> None:
        with self.client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "stream": True,
                "max_tokens": 80,
                "messages": [
                    {
                        "role": "user",
                        "content": "Explain the difference between latency and throughput briefly.",
                    }
                ],
            },
            stream=True,
            catch_response=True,
            name="POST /v1/chat/completions [stream]",
        ) as response:
            if response.status_code == 200:
                for _ in response.iter_lines():
                    pass
                response.success()
            elif response.status_code in {429, 503}:
                response.success()
            else:
                response.failure(f"unexpected status {response.status_code}")

    @task(1)
    def list_models(self) -> None:
        self.client.get(
            "/v1/models",
            headers={"Authorization": f"Bearer {self.api_key}"},
            name="GET /v1/models",
        )
