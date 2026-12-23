"""Email notifications for tickets (SMTP). Sent from FastAPI background tasks."""
import logging
import smtplib
import ssl
from email.message import EmailMessage

from .config import settings
from .db import Ticket

log = logging.getLogger("notifications")

STATUS_FR = {"open": "ouvert", "in_progress": "en cours de traitement",
             "resolved": "résolu", "closed": "fermé"}


def _staff_recipients() -> list[str]:
    return [a.strip() for a in settings.staff_email.split(",") if a.strip()]


def send_email(to: list[str], subject: str, body: str) -> bool:
    """Send a plain-text email. Never raises: a mail failure must not break the API."""
    to = [a for a in to if a]
    if not to:
        return False
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = ", ".join(to)
    msg["Subject"] = subject
    msg.set_content(body)

    if not settings.smtp_host:
        log.info("SMTP non configuré — email non envoyé.\nTo: %s\nSubject: %s\n\n%s", msg["To"], subject, body)
        return False
    try:
        ctx = ssl.create_default_context()
        if settings.smtp_ssl:
            server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=ctx, timeout=20)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20)
        with server:
            if settings.smtp_starttls and not settings.smtp_ssl:
                server.starttls(context=ctx)
            server.ehlo()
            # Prefer AUTH LOGIN: on some networks Gmail drops the connection on AUTH PLAIN
            if "LOGIN" in server.esmtp_features.get("auth", "").upper().split():
                server.esmtp_features["auth"] = "LOGIN"
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
        log.info("Email envoyé à %s : %s", msg["To"], subject)
        return True
    except Exception:  # noqa: BLE001
        log.exception("Échec d'envoi de l'email à %s", msg["To"])
        return False


# ---------- message builders ----------

def ticket_created_student(t: Ticket) -> tuple[str, str]:
    return (
        f"[Ticket #{t.id}] Votre demande a bien été reçue",
        f"Bonjour {t.student_name},\n\n"
        f"Votre ticket #{t.id} « {t.subject} » a été enregistré.\n"
        f"L'administration vous répondra dès que possible.\n\n"
        f"Votre question :\n{t.question}\n\n"
        f"Suivre le ticket : {settings.public_url}/api/tickets/{t.id}?email={t.student_email}\n\n"
        f"— Assistant scolaire",
    )


def ticket_created_staff(t: Ticket) -> tuple[str, str]:
    return (
        f"[Nouveau ticket #{t.id}] ({t.priority}) {t.subject}",
        f"Élève : {t.student_name} {t.student_email or ''}\n"
        f"Catégorie : {t.category} — Priorité : {t.priority}\n\n"
        f"Question :\n{t.question}\n\n"
        f"Réponse de l'IA :\n{t.ai_answer or '(aucune)'}\n\n"
        f"Traiter : {settings.public_url}/admin",
    )


def ticket_updated_student(t: Ticket) -> tuple[str, str]:
    body = (f"Bonjour {t.student_name},\n\n"
            f"Votre ticket #{t.id} « {t.subject} » est maintenant : {STATUS_FR.get(t.status, t.status)}.\n")
    if t.staff_response:
        body += f"\nRéponse de l'administration :\n{t.staff_response}\n"
    body += "\n— Assistant scolaire"
    return f"[Ticket #{t.id}] Mise à jour : {STATUS_FR.get(t.status, t.status)}", body


# ---------- events ----------

def notify_ticket_created(t: Ticket) -> None:
    if t.student_email:
        send_email([t.student_email], *ticket_created_student(t))
    send_email(_staff_recipients(), *ticket_created_staff(t))


def notify_ticket_updated(t: Ticket) -> None:
    if t.student_email:
        send_email([t.student_email], *ticket_updated_student(t))
