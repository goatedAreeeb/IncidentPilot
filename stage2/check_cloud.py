"""Mount into the runtime in CI only. Reject changes to the image boundary without an AWS account."""

import importlib.util
import json
import os
import platform
import ssl
import unittest
from dataclasses import asdict
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

import boto3
from botocore.response import StreamingBody
from botocore.stub import Stubber
from fastapi.testclient import TestClient

from stage2.evidence import Observation, vector
from stage2.providers import TITAN, Bedrock
from stage2.runtime import app, db_settings


class CloudImageTests(unittest.TestCase):
    def test_runtime_isolation(self):
        self.assertEqual(platform.machine(), "aarch64")
        self.assertNotEqual(os.getuid(), 0)
        self.assertEqual(os.environ["PILOT_RUNTIME"], "agentcore")
        self.assertNotIn("ENABLE_BEDROCK", os.environ)
        self.assertNotIn("PILOT_CLOUD_APPROVED", os.environ)
        for module in (
            "lab",
            "catalog",
            "retrieval_eval",
            "outage_check",
            "decision_eval",
            "test_runtime",
        ):
            self.assertIsNone(importlib.util.find_spec("stage2." + module))
        self.assertGreater(
            len(ssl.create_default_context(cafile="/app/rds-ca.pem").get_ca_certs()), 0
        )

    def test_disabled_runtime(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/ping").json()["status"], "Healthy")
            item = Observation(uuid4().hex, "55P03", 181, 503)
            response = client.post("/invocations", json=asdict(item))
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json(), {"error": "investigation_unavailable"})

    def test_one_switch_cannot_contact_aws(self):
        with patch("boto3.client") as create:
            for switch in ("ENABLE_BEDROCK", "PILOT_CLOUD_APPROVED"):
                with (
                    self.subTest(switch=switch),
                    patch.dict(os.environ, {switch: "true"}, clear=True),
                ):
                    with self.assertRaisesRegex(RuntimeError, "disabled"):
                        db_settings(True)
                    with self.assertRaisesRegex(RuntimeError, "disabled"):
                        Bedrock()
            create.assert_not_called()

    @patch.dict(
        os.environ,
        {
            "AWS_EC2_METADATA_DISABLED": "true",
            "AWS_ACCESS_KEY_ID": "offline",
            "AWS_SECRET_ACCESS_KEY": "offline",
            "AWS_REGION": "us-east-1",
            "BEDROCK_MODEL_ID": "amazon.nova-lite-v1:0",
            "PILOT_CLOUD_APPROVED": "true",
            "ENABLE_BEDROCK": "true",
        },
    )
    def test_bedrock_request_shape(self):
        from strands.models import BedrockModel

        models = Bedrock()
        self.addCleanup(models.close)
        self.assertIsInstance(models.model(), BedrockModel)
        raw = json.dumps({"embedding": [0.0625] * 256}).encode()
        with Stubber(models.client) as stub:
            stub.add_response(
                "invoke_model",
                {"body": StreamingBody(BytesIO(raw), len(raw)), "contentType": "application/json"},
                {
                    "modelId": TITAN,
                    "body": json.dumps({"inputText": "test", "dimensions": 256, "normalize": True}),
                    "contentType": "application/json",
                    "accept": "application/json",
                },
            )
            self.assertEqual(len(json.loads(vector(models.embed("test"), models.dimension))), 256)
            stub.assert_no_pending_responses()

    @patch.dict(
        os.environ,
        {
            "AWS_REGION": "us-east-1",
            "PILOT_SECRET_ARN": "offline",
            "PILOT_DB_HOST": "offline.invalid",
            "PILOT_DB_NAME": "pilot",
            "PILOT_CLOUD_APPROVED": "true",
            "ENABLE_BEDROCK": "true",
        },
    )
    def test_secret_role_and_tls(self):
        client = boto3.client(
            "secretsmanager",
            region_name="us-east-1",
            aws_access_key_id="offline",
            aws_secret_access_key="offline",
        )
        with Stubber(client) as stub, patch("boto3.client", return_value=client):
            for role in ("investigator", "postgres"):
                stub.add_response(
                    "get_secret_value",
                    {"SecretString": json.dumps({"username": role, "password": "offline"})},
                    {"SecretId": "offline"},
                )
            config = db_settings(True)
            self.assertEqual(config["user"], "investigator")
            self.assertEqual(config["sslmode"], "verify-full")
            self.assertEqual(config["sslrootcert"], "/app/rds-ca.pem")
            with self.assertRaisesRegex(ValueError, "wrong database role"):
                db_settings(True)
            stub.assert_no_pending_responses()


if __name__ == "__main__":
    unittest.main(verbosity=2)
