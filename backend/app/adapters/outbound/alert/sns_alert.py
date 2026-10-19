"""Explicit SNS publish outcomes; provider failure never becomes simulated success."""

from typing import Any

import boto3
from starlette.concurrency import run_in_threadpool


class SnsAlertAdapter:
    def __init__(self, *, topic_arn="", aws_region="eu-central-1", sns_client: Any = None):
        self.topic_arn = topic_arn.strip()
        self.aws_region = aws_region
        self._sns_client = sns_client

    async def send_alert(self, subject, message):
        if not self.topic_arn:
            return {
                "status": "not_configured",
                "message": "SNS_TOPIC_ARN is not configured; no notification was published.",
            }
        if not subject or len(subject) >= 100 or any(ord(c) < 32 for c in subject):
            raise ValueError("Invalid SNS subject")

        def publish():
            client = self._sns_client or boto3.client("sns", region_name=self.aws_region)
            return client.publish(TopicArn=self.topic_arn, Subject=subject, Message=message)

        response = await run_in_threadpool(publish)
        if not response.get("MessageId"):
            raise RuntimeError("SNS did not return a publication ID")
        return {
            "status": "published",
            "message_id": response["MessageId"],
            "message": "Published to SNS; recipient delivery is not confirmed.",
        }
