"""Wildberries request formats and promotion API compatibility."""
from __future__ import annotations

import base64
import binascii
from typing import Any

from core.client import MarketplaceClient
from core.errors import make_error
from core.registry import EndpointSpec


class WildberriesClient(MarketplaceClient):
    def _request_body(self, operation_id: str | None, body: Any, headers: dict) -> dict:
        if operation_id == "wb_post_api_feedbacks_pins":
            pins = body.get("pins") if isinstance(body, dict) else body
            if not isinstance(pins, list) or not 1 <= len(pins) <= 500 or not all(
                isinstance(pin, dict) for pin in pins
            ):
                raise ValueError("Provide 1–500 review objects in body.pins.")
            return {"json": pins}
        if operation_id != "wb_post_content_media_file":
            return super()._request_body(operation_id, body, headers)

        # Accept inline bytes only. Never open a local path or fetch a URL.
        if not isinstance(body, dict):
            raise ValueError("Provide nmId, photoNumber, format and file_base64.")
        nm, number = body.get("nmId"), body.get("photoNumber")
        if type(nm) is not int or nm <= 0 or type(number) is not int or not 1 <= number <= 30:
            raise ValueError("Expected a positive nmId and a photoNumber from 1 to 30.")
        types = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
                 "gif": "image/gif", "webp": "image/webp", "bmp": "image/bmp",
                 "mp4": "video/mp4", "mov": "video/quicktime"}
        ext = str(body.get("format", "")).lower()
        if ext not in types:
            raise ValueError("Unsupported WB media format.")
        video = types[ext].startswith("video/")
        if video and number != 1:
            raise ValueError("WB requires photoNumber=1 for videos.")
        maximum = (50 if video else 32) * 1024 * 1024
        encoded = body.get("file_base64")
        if not isinstance(encoded, str) or not encoded or len(encoded) > 4 * ((maximum + 2) // 3):
            raise ValueError("Missing or oversized file_base64.")
        try:
            content = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            raise ValueError("Invalid file_base64.") from None
        if len(content) > maximum:
            raise ValueError("WB media file is too large.")
        headers["X-Nm-Id"] = str(nm)
        headers["X-Photo-Number"] = str(number)
        return {"files": {"uploadfile": ("media." + ext, content, types[ext])}}

    async def call_spec(
        self,
        spec: EndpointSpec,
        *,
        path_values: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
        json_body: Any = None,
        creds_override: dict[str, str] | None = None,
    ) -> dict:
        def invalid(message: str) -> dict:
            return make_error("invalid_params", message,
                              operation_id=spec.operation_id, endpoint=spec.path)

        legacy_id = None
        if spec.operation_id == "wb_adv_budget":
            query = dict(query or {})
            if "id" in query:
                if json_body is not None:
                    return invalid("Use query.id or body.advertIds, not both.")
                value = query.pop("id")
                if isinstance(value, int) and not isinstance(value, bool):
                    legacy_id = value
                elif isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 19:
                    legacy_id = int(value)
                else:
                    return invalid("query.id must be a positive integer.")
                json_body = {"advertIds": [legacy_id]}
            ids = json_body.get("advertIds") if isinstance(json_body, dict) else None
            if query or not isinstance(ids, list) or not 1 <= len(ids) <= 50 or any(
                type(i) is not int or not 0 < i <= 2**63 - 1 for i in ids
            ):
                return invalid("Pass 1–50 positive integer campaign IDs in body.advertIds.")

        elif spec.operation_id == "wb_get_api_advert_adverts":
            query = dict(query or {})
            for old, new in (("ids", "advertIds"), ("payment_type", "paymentType")):
                if old in query:
                    if new in query:
                        return invalid(f"Use query.{new} or query.{old}, not both.")
                    query[new] = query.pop(old)
            if "advertIds" in query and len(query) != 1:
                return invalid("WB adverts v3 requires advertIds without other query parameters.")
            if "statuses" in query:
                statuses = str(query["statuses"]).split(",")
                if any(status not in {"4", "7", "9", "11"} for status in statuses):
                    return invalid("WB adverts v3 list supports statuses 4,7,9,11 only.")

        response = await super().call_spec(
            spec, path_values=path_values, query=query or None,
            json_body=json_body, creds_override=creds_override,
        )
        if legacy_id is not None and response.get("ok"):
            # Preserve the single-ID caller's top-level total without inventing
            # the v1 cash/net breakdown or a zero for an omitted campaign.
            data = response.get("data")
            rows = data.get("adverts") if isinstance(data, dict) else None
            if not isinstance(rows, list):
                return make_error("server_error", "Unexpected WB budget response: missing adverts list.",
                                  operation_id=spec.operation_id, endpoint=spec.path)
            for row in rows:
                if isinstance(row, dict) and row.get("advertId") == legacy_id and "total" in row:
                    return {**response, "data": {**data, "total": row["total"]}}
            return make_error("not_found", "WB did not return a budget for this campaign.",
                              operation_id=spec.operation_id, endpoint=spec.path)
        return response
