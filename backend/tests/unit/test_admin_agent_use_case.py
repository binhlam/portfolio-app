from unittest.mock import Mock

import pytest

from app.adapters.outbound.alert.sns_alert import SnsAlertAdapter


async def test_missing_sns_is_not_delivered():
    assert (await SnsAlertAdapter().send_alert("Subject", "Body"))["status"] == "not_configured"


async def test_sns_returns_publish_receipt_not_delivery():
    client = Mock()
    client.publish.return_value = {"MessageId": "id"}
    result = await SnsAlertAdapter(topic_arn="test", sns_client=client).send_alert(
        "Thông báo", "Body"
    )
    assert result["status"] == "published"
    assert client.publish.call_args.kwargs["Subject"] == "Thông báo"


async def test_sns_provider_failure_propagates():
    client = Mock()
    client.publish.side_effect = TimeoutError()
    with pytest.raises(TimeoutError):
        await SnsAlertAdapter(topic_arn="test", sns_client=client).send_alert("Subject", "Body")
