"""Explicit bounded one-shot drain, separate from HTTP and the transit scheduler."""

from logging import getLogger
from time import sleep

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.clock import SystemClock
from app.core.config import EmailWorkerSettings
from app.core.mailer import ConsoleMailer, DeliveryState, Mailer
from app.core.resend_mailer import ResendMailer
from app.db.connection import postgres_engine, postgres_url
from app.services.account_locks import ADVISORY_LOCK_NAMESPACE
from app.services.email_outbox import TransitDeliveryBudget, deliver_next

_MAIL_WORKER_LOCK_ID = 4


def main() -> int:
    logger = getLogger(__name__)
    resend = None
    engine = None
    try:
        settings = EmailWorkerSettings()
        if settings.MAIL_PROVIDER == "disabled":
            return 0
        mailer: Mailer = ConsoleMailer()
        if settings.MAIL_PROVIDER == "resend":
            if not settings.RESEND_API_KEY:
                return 1
            resend = ResendMailer(
                api_key=settings.RESEND_API_KEY, timeout_seconds=settings.MAIL_TIMEOUT_SECONDS
            )
            mailer = resend
        worker_url = settings.KUNDALI_MAIL_DATABASE_URL
        if worker_url is None:
            return 1
        engine = postgres_engine(postgres_url(worker_url, settings.KUNDALI_DB_CA_FILE))
        factory = sessionmaker(engine)
        clock = SystemClock()
        params = {"namespace": ADVISORY_LOCK_NAMESPACE, "key": _MAIL_WORKER_LOCK_ID}
        # A session-level guard supplies one sending cadence per database. The
        # connection stays in driver autocommit and owns no account or row locks.
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as guard:
            if not guard.scalar(text("SELECT pg_try_advisory_lock(:namespace, :key)"), params):
                return 0
            try:
                transit_budget = TransitDeliveryBudget(
                    min(settings.TRANSIT_EMAIL_DRAIN_LIMIT, settings.MAIL_DRAIN_LIMIT - 1)
                )
                for _ in range(settings.MAIL_DRAIN_LIMIT):
                    result = deliver_next(
                        factory,
                        settings=settings,
                        clock=clock,
                        mailer=mailer,
                        transit_budget=transit_budget,
                    )
                    if result is None:
                        break
                    logger.info("transactional_email_%s", result.value)
                    if result == DeliveryState.THROTTLED:
                        break
                    sleep(settings.MAIL_SEND_INTERVAL_SECONDS)
            finally:
                guard.execute(text("SELECT pg_advisory_unlock(:namespace, :key)"), params)
    except Exception:
        # Configuration, storage and transport errors may carry private inputs.
        logger.error("transactional_email_drain_failed")
        return 1
    finally:
        if resend is not None:
            resend.close()
        if engine is not None:
            engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
