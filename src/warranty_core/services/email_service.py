from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage as MIMEEmailMessage
import os
import smtplib
import ssl
from typing import List

@dataclass
class EmailMessage:
    message_id: str
    recipient: str
    subject: str
    body_text: str
    sent_at: datetime
    is_success: bool = True
    error_message: str = ""

class IEmailService(ABC):
    @abstractmethod
    def send_email(self, recipient: str, subject: str, body_text: str) -> bool:
        pass

    @abstractmethod
    def get_sent_messages(self) -> List[EmailMessage]:
        pass

class MockEmailService(IEmailService):
    def __init__(self):
        self._sent_messages: List[EmailMessage] = []
        self._simulate_failure: bool = False

    def set_failure_simulation(self, should_fail: bool) -> None:
        self._simulate_failure = should_fail

    def send_email(self, recipient: str, subject: str, body_text: str) -> bool:
        now_dt = datetime.now(timezone.utc)
        if self._simulate_failure:
            msg = EmailMessage(
                message_id=f"MSG_{len(self._sent_messages)+1:04d}",
                recipient=recipient,
                subject=subject,
                body_text=body_text,
                sent_at=now_dt,
                is_success=False,
                error_message="SMTP connection timed out"
            )
            self._sent_messages.append(msg)
            return False

        msg = EmailMessage(
            message_id=f"MSG_{len(self._sent_messages)+1:04d}",
            recipient=recipient,
            subject=subject,
            body_text=body_text,
            sent_at=now_dt,
            is_success=True
        )
        self._sent_messages.append(msg)
        return True

    def get_sent_messages(self) -> List[EmailMessage]:
        return list(self._sent_messages)

    def clear(self) -> None:
        self._sent_messages.clear()


class SMTPEmailService(IEmailService):
    """SMTP adapter for deployment; credentials are read from environment only."""

    def __init__(
        self,
        host: str,
        port: int,
        from_address: str,
        username: str | None = None,
        password: str | None = None,
        use_ssl: bool = False,
        starttls: bool = True,
        timeout_seconds: float = 10.0,
    ):
        self.host = host.strip()
        self.port = port
        self.from_address = from_address.strip()
        self.username = username.strip() if username else None
        self.password = password
        self.use_ssl = use_ssl
        self.starttls = starttls
        self.timeout_seconds = timeout_seconds
        self._sent_messages: List[EmailMessage] = []

        if not self.host or not self.from_address or not 1 <= self.port <= 65535:
            raise ValueError("SMTP host, sender address, and a valid port are required.")
        if self.use_ssl and self.starttls:
            raise ValueError("Configure either SMTP SSL or STARTTLS, not both.")
        if not self.use_ssl and not self.starttls:
            raise ValueError("SMTP transport must use SSL or STARTTLS.")
        if bool(self.username) != bool(self.password):
            raise ValueError("SMTP username and password must be configured together.")

    @classmethod
    def from_environment(cls):
        host = os.getenv("SMTP_HOST", "").strip()
        if not host:
            return None

        use_ssl = os.getenv("SMTP_USE_SSL", "false").strip().lower() in {"1", "true", "yes"}
        default_starttls = "false" if use_ssl else "true"
        starttls = os.getenv("SMTP_STARTTLS", default_starttls).strip().lower() in {"1", "true", "yes"}
        return cls(
            host=host,
            port=int(os.getenv("SMTP_PORT", "465" if use_ssl else "587")),
            from_address=os.getenv("SMTP_FROM_ADDRESS", "").strip(),
            username=os.getenv("SMTP_USERNAME"),
            password=os.getenv("SMTP_PASSWORD"),
            use_ssl=use_ssl,
            starttls=starttls,
            timeout_seconds=float(os.getenv("SMTP_TIMEOUT_SECONDS", "10")),
        )

    def send_email(self, recipient: str, subject: str, body_text: str) -> bool:
        sent_at = datetime.now(timezone.utc)
        message = MIMEEmailMessage()
        message["From"] = self.from_address
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body_text)

        success = False
        error_message = ""
        try:
            context = ssl.create_default_context()
            if self.use_ssl:
                with smtplib.SMTP_SSL(
                    self.host,
                    self.port,
                    timeout=self.timeout_seconds,
                    context=context,
                ) as server:
                    success, error_message = self._send_with_server(server, message)
            else:
                with smtplib.SMTP(
                    self.host,
                    self.port,
                    timeout=self.timeout_seconds,
                ) as server:
                    server.ehlo()
                    server.starttls(context=context)
                    server.ehlo()
                    success, error_message = self._send_with_server(server, message)
        except (OSError, smtplib.SMTPException, ValueError) as exc:
            error_message = f"{type(exc).__name__}: {str(exc)[:300]}"

        self._sent_messages.append(EmailMessage(
            message_id=f"SMTP_{len(self._sent_messages) + 1:04d}",
            recipient=recipient,
            subject=subject,
            body_text=body_text,
            sent_at=sent_at,
            is_success=success,
            error_message=error_message,
        ))
        return success

    def _send_with_server(self, server, message: MIMEEmailMessage) -> tuple[bool, str]:
        server.ehlo()
        self._authenticate(server)
        refused = server.send_message(message)
        if refused:
            return False, "SMTP server refused the message recipient."
        return True, ""

    def _authenticate(self, server) -> None:
        if self.username and self.password:
            server.login(self.username, self.password)

    def get_sent_messages(self) -> List[EmailMessage]:
        return list(self._sent_messages)
