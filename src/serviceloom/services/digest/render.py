"""HTML rendering for digest emails."""

from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from serviceloom.core.models import DigestFailure, DigestItem

_TEMPLATE_DIR = Path(__file__).parent / "templates"
_environment = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)


def render_digest_email(
    since: datetime,
    until: datetime,
    items: list[DigestItem],
    failures: list[DigestFailure],
) -> str:
    template = _environment.get_template("digest.html.j2")
    return template.render(
        since=since.strftime("%Y-%m-%d"),
        until=until.strftime("%Y-%m-%d"),
        items=items,
        failures=failures,
    )
