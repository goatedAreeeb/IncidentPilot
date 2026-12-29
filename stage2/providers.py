"""Operator-configured models only. The agent cannot select a URL or an AWS resource."""

import json
import os

LOCAL = "http://models:11434"
EMBED = "all-minilm:22m"
CHAT = "qwen2.5:1.5b-instruct"
TITAN = "amazon.titan-embed-text-v2:0"
PINNED = {
    EMBED: "1b226e2802dbb772b5fc32a58f103ca1804ef7501331012de126ab22f67475ef",
    CHAT: "65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b",
}


class ModelUnavailable(RuntimeError):
    """The local service could not prove that the configured models are available."""


class Local:
    dimension = 384
    encoder = EMBED + "@" + PINNED[EMBED]
    name = CHAT + "@" + PINNED[CHAT]

    def __init__(self):
        import httpx

        self.http = httpx.Client(base_url=LOCAL, timeout=25, trust_env=False)
        self._verified = False

    def verify(self) -> None:
        """Check pins before first provider use, once per investigation."""
        if self._verified:
            return
        import httpx

        try:
            response = self.http.get("/api/tags", timeout=5)
            response.raise_for_status()
            tags = {x["name"]: x["digest"] for x in response.json()["models"]}
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            raise ModelUnavailable from exc
        if any(tags.get(name) != sha for name, sha in PINNED.items()):
            raise ModelUnavailable
        self._verified = True

    def embed(self, text: str) -> list[float]:
        self.verify()
        r = self.http.post("/api/embed", json={"model": EMBED, "input": text, "truncate": False})
        r.raise_for_status()
        return r.json()["embeddings"][0]

    def model(self):
        self.verify()
        from strands.models.ollama import OllamaModel

        return OllamaModel(
            host=LOCAL,
            model_id=CHAT,
            options={"temperature": 0, "num_ctx": 4096, "num_predict": 128, "seed": 73},
            ollama_client_args={"timeout": 45, "trust_env": False},
        )

    def close(self):
        self.http.close()


def require_cloud_approval() -> None:
    """Check both operator decisions before opening a cloud client."""
    if (
        os.environ.get("PILOT_CLOUD_APPROVED") != "true"
        or os.environ.get("ENABLE_BEDROCK") != "true"
    ):
        raise RuntimeError("cloud disabled")


class Bedrock:
    dimension = 256
    encoder = TITAN + "-256"

    def __init__(self):
        require_cloud_approval()
        import boto3
        from botocore.config import Config

        self.name = os.environ["BEDROCK_MODEL_ID"]
        self.region = os.environ["AWS_REGION"]
        self.client = boto3.client(
            "bedrock-runtime",
            region_name=self.region,
            config=Config(connect_timeout=3, read_timeout=15, retries={"total_max_attempts": 1}),
        )

    def embed(self, text: str) -> list[float]:
        require_cloud_approval()
        reply = self.client.invoke_model(
            modelId=TITAN,
            body=json.dumps({"inputText": text, "dimensions": 256, "normalize": True}),
            contentType="application/json",
            accept="application/json",
        )
        return json.loads(reply["body"].read())["embedding"]

    def model(self):
        require_cloud_approval()
        from botocore.config import Config
        from strands.models import BedrockModel

        return BedrockModel(
            model_id=self.name,
            region_name=self.region,
            max_tokens=160,
            temperature=0,
            boto_client_config=Config(
                connect_timeout=3, read_timeout=30, retries={"total_max_attempts": 1}
            ),
        )

    def close(self):
        self.client.close()
