"""Tests for non-dict JSON error bodies in raise_for_status."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.exceptions import Forbidden, InvalidRequest, raise_for_status


def _fake_error_response(status: int, json_body: object) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    resp.content_type = "application/json"
    resp.json = AsyncMock(return_value=json_body)
    return resp


class RaiseForStatusNonDictJsonTests(IsolatedAsyncioTestCase):
    async def test_json_list_error_body_raises_fleet_error(self) -> None:
        resp = _fake_error_response(403, ["forbidden"])
        with self.assertRaises(Forbidden) as ctx:
            await raise_for_status(resp)
        self.assertIsNone(ctx.exception.data)

    async def test_json_string_error_body_raises_fleet_error(self) -> None:
        resp = _fake_error_response(400, "bad request")
        with self.assertRaises(InvalidRequest) as ctx:
            await raise_for_status(resp)
        self.assertIsNone(ctx.exception.data)
