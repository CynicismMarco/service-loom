"""Notification adapters."""

import smtplib
from email.message import EmailMessage
from typing import Protocol


class Notifier(Protocol):
    def send_html(self, subject: str, recipients: list[str], html: str) -> None:
        ...


class SmtpNotifier:
    def __init__(
        self,
        host: str,
        port: int,
        sender: str,
        username: str = "",
        password: str = "",
        use_tls: bool = False,
        use_ssl: bool = False,
        timeout: float = 30.0,
    ) -> None:
        self._host = host
        self._port = port
        self._sender = sender
        self._username = username
        self._password = password
        self._use_tls = use_tls
        self._use_ssl = use_ssl
        self._timeout = timeout

    def send_html(self, subject: str, recipients: list[str], html: str) -> None:
        if not recipients:
            return

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self._sender
        message["To"] = ", ".join(recipients)
        message.set_content("请使用支持 HTML 的邮件客户端查看本邮件。")
        message.add_alternative(html, subtype="html")

        if self._use_ssl:
            server: smtplib.SMTP = smtplib.SMTP_SSL(
                self._host, self._port, timeout=self._timeout
            )
        else:
            server = smtplib.SMTP(self._host, self._port, timeout=self._timeout)

        with server:
            if self._use_tls:
                server.starttls()
            if self._username:
                server.login(self._username, self._password)
            server.send_message(message)
