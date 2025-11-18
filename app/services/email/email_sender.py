"""
Gmail SMTP email sender

Sends emails via Gmail SMTP with support for HTML and plain text.
"""
import smtplib
import asyncio
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional
from app.services.email.templates import generate_investment_email, generate_plain_text_email
from app.models.response import InvestmentDetail
from app.utils.exceptions import EmailError, EmailAuthError, EmailSendError
from app.utils.retry import retry
from app.utils.logger import get_logger

logger = get_logger(__name__)


class EmailSender:
    """
    Email sender using Gmail SMTP.

    Requires Gmail app password (not regular password):
    1. Go to Google Account settings
    2. Security > 2-Step Verification
    3. App passwords > Generate password for "Mail"
    """

    def __init__(
        self,
        gmail_user: str,
        gmail_password: str,
        smtp_server: str = "smtp.gmail.com",
        smtp_port: int = 465,
        timeout: int = 30
    ):
        """
        Initialize email sender.

        Args:
            gmail_user: Gmail email address
            gmail_password: Gmail app password (16 characters)
            smtp_server: SMTP server address
            smtp_port: SMTP port (465 for SSL)
            timeout: Connection timeout
        """
        self.gmail_user = gmail_user
        self.gmail_password = gmail_password
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.timeout = timeout

        logger.info(
            f"[EmailSender] Initialized for {gmail_user}",
            extra={"server": smtp_server, "port": smtp_port}
        )

    @retry(max_attempts=2, backoff=5.0, exceptions=(smtplib.SMTPException,))
    async def send_investment_report(
        self,
        recipient: str,
        article_title: str,
        article_url: str,
        article_published_date: Optional[str],
        investments: list[InvestmentDetail],
        processing_time: float,
        scraping_method: str,
        parsing_method: str,
    ) -> bool:
        """
        Send investment report email.

        Args:
            recipient: Recipient email address
            article_title: Article title
            article_url: Article URL
            article_published_date: Publication date
            investments: List of investment details
            processing_time: Processing time in seconds
            scraping_method: Scraping method used
            parsing_method: Parsing method used

        Returns:
            True if email sent successfully

        Raises:
            EmailAuthError: If authentication fails
            EmailSendError: If sending fails
        """
        logger.info(
            f"[EmailSender] Sending report to {recipient}",
            extra={
                "recipient": recipient,
                "investment_count": len(investments)
            }
        )

        try:
            # Generate email content
            html_content = generate_investment_email(
                article_title=article_title,
                article_url=article_url,
                article_published_date=article_published_date or "",
                investments=investments,
                processing_time=processing_time,
                scraping_method=scraping_method,
                parsing_method=parsing_method,
            )

            plain_text = generate_plain_text_email(
                article_title=article_title,
                article_url=article_url,
                investments=investments,
            )

            # Create subject
            investment_count = len(investments)
            subject = f"Investment Report: {article_title} ({investment_count} investment{'s' if investment_count != 1 else ''})"

            # Send email (run in thread since SMTP is blocking)
            await asyncio.to_thread(
                self._send_email,
                recipient=recipient,
                subject=subject,
                html_content=html_content,
                plain_text=plain_text
            )

            logger.info(
                f"[EmailSender] ✅ Email sent successfully to {recipient}",
                extra={"recipient": recipient}
            )

            return True

        except EmailAuthError:
            raise

        except EmailSendError:
            raise

        except Exception as e:
            logger.error(f"[EmailSender] Failed to send email: {e}", exc_info=True)
            raise EmailSendError(
                f"Failed to send email: {str(e)}",
                details={"recipient": recipient, "error": str(e)}
            ) from e

    def _send_email(
        self,
        recipient: str,
        subject: str,
        html_content: str,
        plain_text: str
    ):
        """
        Send email via Gmail SMTP (synchronous).

        Args:
            recipient: Recipient email
            subject: Email subject
            html_content: HTML content
            plain_text: Plain text content

        Raises:
            EmailAuthError: If authentication fails
            EmailSendError: If sending fails
        """
        try:
            # Create message
            message = MIMEMultipart('alternative')
            message['Subject'] = subject
            message['From'] = self.gmail_user
            message['To'] = recipient

            # Attach plain text and HTML parts
            part1 = MIMEText(plain_text, 'plain')
            part2 = MIMEText(html_content, 'html')

            message.attach(part1)
            message.attach(part2)

            # Connect to Gmail SMTP
            with smtplib.SMTP_SSL(
                self.smtp_server,
                self.smtp_port,
                timeout=self.timeout
            ) as server:
                # Login
                try:
                    server.login(self.gmail_user, self.gmail_password)
                except smtplib.SMTPAuthenticationError as e:
                    logger.error(f"[EmailSender] Authentication failed: {e}")
                    raise EmailAuthError(
                        "Gmail authentication failed. Check your email and app password.",
                        details={
                            "email": self.gmail_user,
                            "error": str(e)
                        }
                    ) from e

                # Send email
                server.sendmail(
                    self.gmail_user,
                    recipient,
                    message.as_string()
                )

        except EmailAuthError:
            raise

        except smtplib.SMTPException as e:
            logger.error(f"[EmailSender] SMTP error: {e}")
            raise EmailSendError(
                f"SMTP error: {str(e)}",
                details={"recipient": recipient, "error": str(e)}
            ) from e

        except Exception as e:
            logger.error(f"[EmailSender] Unexpected error: {e}")
            raise EmailSendError(
                f"Unexpected email error: {str(e)}",
                details={"recipient": recipient, "error": str(e)}
            ) from e

    async def send_test_email(self, recipient: str) -> bool:
        """
        Send a test email to verify configuration.

        Args:
            recipient: Recipient email

        Returns:
            True if test email sent successfully
        """
        logger.info(f"[EmailSender] Sending test email to {recipient}")

        try:
            html_content = """
            <html>
            <body style="font-family: Arial, sans-serif; padding: 20px;">
                <h2 style="color: #667eea;">✅ Email Configuration Test</h2>
                <p>This is a test email from Investment Parser API.</p>
                <p>If you received this, your email configuration is working correctly!</p>
                <hr>
                <p style="color: #666; font-size: 12px;">
                    Generated by Investment Parser API
                </p>
            </body>
            </html>
            """

            plain_text = """
            Email Configuration Test

            This is a test email from Investment Parser API.
            If you received this, your email configuration is working correctly!

            ---
            Generated by Investment Parser API
            """

            await asyncio.to_thread(
                self._send_email,
                recipient=recipient,
                subject="Investment Parser API - Test Email",
                html_content=html_content,
                plain_text=plain_text
            )

            logger.info(f"[EmailSender] ✅ Test email sent to {recipient}")
            return True

        except Exception as e:
            logger.error(f"[EmailSender] Test email failed: {e}")
            raise
