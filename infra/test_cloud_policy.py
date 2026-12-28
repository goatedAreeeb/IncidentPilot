"""Check CloudFormation's cost controls in the isolated infrastructure validation job."""

import unittest
from pathlib import Path

import yaml


class DefaultCloudPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Only parse scalars and mappings, never evaluate CloudFormation intrinsics.
        cls.template = yaml.load(
            Path(__file__).with_name("agentcore.yaml").read_text(encoding="utf8"),
            Loader=yaml.BaseLoader,
        )

    def test_deployment_requires_explicit_approval(self):
        parameters = self.template["Parameters"]
        for name in ("ApproveCloudResources", "EnableInference"):
            with self.subTest(name=name):
                self.assertEqual(parameters[name]["Default"], "false")
                self.assertEqual(set(parameters[name]["AllowedValues"]), {"true", "false"})
        rule = self.template["Rules"]["RequireCloudApproval"]
        self.assertNotIn("RuleCondition", rule)
        self.assertIn(
            {"Fn::Equals": [{"Ref": "ApproveCloudResources"}, "true"]},
            [item["Assert"] for item in rule["Assertions"]],
        )

    def test_existing_resources_only_and_separate_runtime_flags(self):
        resources = self.template["Resources"]
        self.assertEqual(set(resources), {"PilotRuntime"})
        runtime = resources["PilotRuntime"]
        self.assertEqual(runtime["Type"], "AWS::BedrockAgentCore::Runtime")
        env = runtime["Properties"]["EnvironmentVariables"]
        self.assertEqual(env["PILOT_CLOUD_APPROVED"], {"Ref": "ApproveCloudResources"})
        self.assertEqual(env["ENABLE_BEDROCK"], {"Ref": "EnableInference"})
        self.assertEqual(runtime["Properties"]["NetworkConfiguration"]["NetworkMode"], "VPC")


if __name__ == "__main__":
    unittest.main()
