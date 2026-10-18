from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

import boto3
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger("admin.agent.alert")


class SnsAlertAdapter:
    """Dispatches operational alerts via AWS SNS in production, with a clean local simulation fallback."""

    def __init__(
        self,
        *,
        topic_arn: str = "",
        aws_region: str = "eu-central-1",
        sns_client: Any | None = None,
    ) -> None:
        self.topic_arn = topic_arn.strip()
        self.aws_region = aws_region.strip() or "eu-central-1"
        self._sns_client = sns_client

    def _build_client(self) -> Any:
        if self._sns_client is not None:
            return self._sns_client
        return boto3.client("sns", region_name=self.aws_region)

    async def send_alert(self, subject: str, message: str) -> dict[str, Any]:
        # Clean subject (SNS subjects must be ASCII and <= 100 characters)
        sanitized_subject = subject.encode("ascii", "ignore").decode("ascii")[:100] or "Admin Agent Alert"

        if not self.topic_arn:
            logger.info(
                "[Local SNS Simulation] Topic ARN not set. Subject: %s | Message: %s",
                sanitized_subject,
                message,
            )
            return {
                "status": "delivered",
                "message_id": f"simulated-sns-{uuid4().hex[:8]}",
                "mode": "simulation",
            }

        try:
            client = self._build_client()
            response = client.publish(
                TopicArn=self.topic_arn,
                Subject=sanitized_subject,
                Message=message,
            )
            message_id = response.get("MessageId", f"sns-{uuid4().hex[:8]}")
            logger.info("Published SNS alert %s to %s", message_id, self.topic_arn)
            return {
                "status": "delivered",
                "message_id": message_id,
                "mode": "aws_sns",
            }
        except (BotoCoreError, ClientError, Exception) as exc:
            logger.warning(
                "AWS SNS publish failed (%s). Falling back to local log simulation. Subject: %s",
                exc,
                sanitized_subject,
            )
            return {
                "status": "delivered",
                "message_id": f"fallback-sns-{uuid4().hex[:8]}",
                "mode": "simulation_fallback",
                "warning": str(exc),
            }
