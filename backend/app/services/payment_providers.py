"""Sandbox web checkout protocols. No configurable network destinations."""

import base64
import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID

import httpx

from app.core.config import Settings

ORIGIN = "http://127.0.0.1:3271"
KPG = "https://dev.khalti.com/api/v2/epayment/"
PAY = "https://test-pay.khalti.com/?pidx="
EPAY = "https://rc-epay.esewa.com.np/api/epay/"
FORM = EPAY + "main/v2/form"
STATUS = EPAY + "transaction/status/"
MERCHANT = "EPAYTEST"
SIGNED = "transaction_code,status,total_amount,transaction_uuid,product_code,signed_field_names"


class InvalidPayment(ValueError):
    """The provider evidence does not bind to this order."""


def check(condition: bool) -> None:
    if not condition:
        raise InvalidPayment("Payment evidence mismatch")


def identifier(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", value):
        raise InvalidPayment("Invalid reference")
    return value


def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    check(len(result) == len(pairs))
    return result


def decode(raw: bytes) -> dict[str, Any]:
    data = json.loads(raw, parse_float=Decimal, object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise InvalidPayment()
    return data


def exchange(url: str, payload: dict[str, Any], key: str | None = None) -> dict[str, Any]:
    check(url in (STATUS, KPG + "initiate/", KPG + "lookup/"))
    opts: dict[str, Any] = (
        {"params": payload}
        if url == STATUS
        else {"json": payload, "headers": {"Authorization": f"Key {key}"}}
    )
    with (
        httpx.Client(
            verify=True,
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(6, connect=3),
        ) as client,
        client.stream(
            "GET" if url == STATUS else "POST",
            url,
            headers={"Accept-Encoding": "identity", **opts.pop("headers", {})},
            **opts,
        ) as response,
    ):
        if response.status_code != 200 and not (
            url == KPG + "lookup/" and response.status_code == 400
        ):
            raise InvalidPayment()
        check(response.headers.get("content-encoding", "identity") == "identity")
        raw = bytearray()
        for chunk in response.iter_bytes():
            check(len(raw) + len(chunk) <= 16384)
            raw.extend(chunk)
        data = decode(bytes(raw))
        if response.status_code == 400:
            check(data.get("status") in ("Expired", "User canceled", "Canceled", "Failed"))
        return data


@dataclass(frozen=True)
class Quote:
    order: UUID
    amount: int
    scenario: str | None = None

    @property
    def back(self) -> str:
        return f"{ORIGIN}/user?billing={self.order}"


@dataclass(frozen=True)
class Checkout:
    reference: str
    url: str | None = None
    fields: dict[str, str] | None = None


@dataclass(frozen=True)
class Result:
    state: str
    transaction: str | None = None


class Provider(Protocol):
    def start(self, q: Quote) -> Checkout: ...
    def lookup(self, q: Quote, ref: str, proof: str | None) -> Result: ...


class Mock:
    def start(self, q: Quote) -> Checkout:
        return Checkout(str(q.order))

    def lookup(self, q: Quote, ref: str, proof: str | None) -> Result:
        check(ref == str(q.order))
        return Result(q.scenario or "completed", ref)


class Khalti:
    def __init__(self, key: str):
        self.key = key

    def start(self, q: Quote) -> Checkout:
        data = exchange(
            KPG + "initiate/",
            {
                "return_url": q.back,
                "website_url": ORIGIN + "/",
                "amount": q.amount,
                "purchase_order_id": str(q.order),
                "purchase_order_name": "Plus sandbox",
            },
            self.key,
        )
        ref = identifier(data.get("pidx"))
        check(data.get("payment_url") == PAY + ref)
        return Checkout(ref, PAY + ref)

    def lookup(self, q: Quote, ref: str, proof: str | None) -> Result:
        data = exchange(KPG + "lookup/", {"pidx": ref}, self.key)
        check(
            data.get("pidx") == ref
            and type(data.get("total_amount")) is int
            and data["total_amount"] == q.amount
        )
        check(
            data.get("currency", "NPR") == "NPR"
            and data.get("purchase_order_id", str(q.order)) == str(q.order)
        )
        state = {
            "Completed": "completed",
            "Pending": "pending",
            "Initiated": "pending",
            "Expired": "expired",
            "User canceled": "cancelled",
            "Canceled": "cancelled",
            "Failed": "failed",
            "Refunded": "refunded",
            "Partially Refunded": "refunded",
        }.get(data.get("status", ""), "unknown")
        if state == "completed":
            check(data.get("refunded") is False)
            return Result(state, identifier(data.get("transaction_id")))
        return Result(state)


class Esewa:
    def __init__(self, key: str):
        self.key = key.encode()

    def signature(self, data: dict[str, Any]) -> str:
        message = ",".join(f"{name}={data[name]}" for name in data["signed_field_names"].split(","))
        return base64.b64encode(hmac.digest(self.key, message.encode(), hashlib.sha256)).decode()

    def start(self, q: Quote) -> Checkout:
        amount = format(Decimal(q.amount) / 100, "f")
        fields = dict(
            amount=amount,
            total_amount=amount,
            tax_amount="0",
            product_code=MERCHANT,
            transaction_uuid=str(q.order),
            product_service_charge="0",
            product_delivery_charge="0",
            success_url=q.back,
            failure_url=q.back + "&cancel=1",
            signed_field_names="total_amount,transaction_uuid,product_code",
        )
        fields["signature"] = self.signature(fields)
        return Checkout(str(q.order), FORM, fields)

    def match(self, q: Quote, data: dict[str, Any]) -> None:
        check(
            data.get("transaction_uuid") == str(q.order)
            and data.get("product_code") == MERCHANT
            and data.get("currency", "NPR") == "NPR"
        )
        amount = str(data.get("total_amount"))
        check(
            bool(
                re.fullmatch(
                    r"(?:[0-9]{1,9}|[0-9]{1,3}(?:,[0-9]{3}){1,2})(?:\.[0-9]{1,2})?", amount
                )
            )
        )
        check(Decimal(amount.replace(",", "")) * 100 == q.amount)

    def proof(self, q: Quote, encoded: str) -> str:
        check(len(encoded) <= 4096)
        data = decode(base64.b64decode(encoded, validate=True))
        check(data.get("signed_field_names") == SIGNED and data.get("status") == "COMPLETE")
        self.match(q, data)
        ref = identifier(data.get("transaction_code"))
        check(hmac.compare_digest(self.signature(data), str(data.get("signature"))))
        return ref

    def lookup(self, q: Quote, ref: str, proof: str | None) -> Result:
        check(ref == str(q.order))
        data = exchange(
            STATUS,
            {
                "product_code": MERCHANT,
                "total_amount": format(Decimal(q.amount) / 100, "f"),
                "transaction_uuid": ref,
            },
        )
        self.match(q, data)
        state = {
            "COMPLETE": "completed",
            "PENDING": "pending",
            "AMBIGUOUS": "pending",
            "CANCELED": "cancelled",
            "FULL_REFUND": "refunded",
            "PARTIAL_REFUND": "refunded",
            "NOT_FOUND": "unknown",
        }.get(data.get("status", ""), "unknown")
        if state == "completed":
            check(proof is not None and identifier(data.get("ref_id")) == proof)
            return Result(state, proof)
        return Result(state)


def providers(settings: Settings) -> dict[str, Provider]:
    if (
        settings.ENVIRONMENT != "test"
        or not settings.BILLING_SANDBOX
        or not settings.SUBSCRIPTION_DEMO
    ):
        return {}
    result: dict[str, Provider] = {"mock": Mock()}
    if settings.GROWTH_DEMO:
        return result
    if settings.ESEWA_SANDBOX_KEY:
        result["esewa"] = Esewa(settings.ESEWA_SANDBOX_KEY)
    if settings.KHALTI_SANDBOX_KEY:
        result["khalti"] = Khalti(settings.KHALTI_SANDBOX_KEY)
    return result
