import logging
from django.conf import settings
import resend

logger = logging.getLogger(__name__)

def enviar_correo_confirmacion_api(to_email, subject, text_content, html_content):
    """Envía un correo usando el SDK oficial de Resend."""
    api_key = getattr(settings, "EMAIL_PROVIDER_API_KEY", None)
    from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "sender@example.com")

    logger.warning("=== INICIO ENVÍO EMAIL RESEND SDK ===")
    logger.warning("API key cargada: %s", bool(api_key))
    logger.warning("Prefijo API key: %s", api_key[:3] if api_key else "NONE")
    logger.warning("From email: %s", from_email)
    logger.warning("To email original: %s", to_email)
    logger.warning("Subject: %s", subject)

    if not api_key:
        logger.error("Falta EMAIL_PROVIDER_API_KEY")
        return False

    resend.api_key = api_key

    if isinstance(to_email, str):
        to_email_list = [to_email]
    elif isinstance(to_email, list):
        to_email_list = to_email
    else:
        to_email_list = list(to_email)

    params = {
        "from": from_email,
        "to": to_email_list,
        "subject": subject,
    }

    if html_content:
        params["html"] = html_content
    if text_content:
        params["text"] = text_content

    try:
        response = resend.Emails.send(params)
        logger.warning("Respuesta Resend SDK: %s", response)
        logger.info("Correo enviado correctamente con Resend SDK")
        logger.warning("=== FIN ENVÍO EMAIL RESEND SDK OK ===")
        return True
    except Exception as e:
        logger.exception("Error enviando con Resend SDK: %s", e)
        logger.warning("=== FIN ENVÍO EMAIL RESEND SDK ERROR ===")
        return False


def _send_mail_task_api(subject, message, recipient_list, html_message):
    logger.warning("Entrando en _send_mail_task_api")
    try:
        result = enviar_correo_confirmacion_api(recipient_list, subject, message, html_message)
        logger.warning("Resultado envío email: %s", result)
        return result
    except Exception as e:
        logger.exception("Error al enviar email a %s: %s", recipient_list, e)
        return False


def enviar_correo_confirmacion_async(subject, message, recipient_list, html_message=None, from_email=None):
    """
    Temporalmente síncrono para depuración.
    """
    logger.warning("Llamando a enviar_correo_confirmacion_async (modo síncrono temporal)")
    return _send_mail_task_api(subject, message, recipient_list, html_message)