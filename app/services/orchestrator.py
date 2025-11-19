"""
Orchestrator service coordinating the complete investment parsing workflow

Brings together scraping, parsing, enrichment, and email sending into
a single cohesive workflow with comprehensive error handling.
"""
import time
import uuid
from typing import Optional
from app.services.scraper.hybrid_scraper import HybridScraper
from app.services.parser.hybrid_parser import HybridParser
from app.services.enrichment.enrichment_service import EnrichmentService
from app.services.email.email_sender import EmailSender
from app.models.request import ProcessInvestmentRequest
from app.models.response import ProcessInvestmentResponse
from app.models.domain import ProcessingResult
from app.utils.logger import get_logger
from app.utils.exceptions import (
    ScraperError,
    ParserError,
    NoInvestmentsFoundError,
    EmailError
)

logger = get_logger(__name__)


class OrchestratorService:
    """
    Main orchestrator coordinating the entire processing workflow.

    Workflow:
    1. Scrape article (hybrid strategy)
    2. Parse investments (hybrid strategy)
    3. Enrich company data (Apollo.io)
    4. Send email report
    5. Return API response

    Handles all errors gracefully, ensuring partial success when possible.
    """

    def __init__(
        self,
        scraper: HybridScraper,
        parser: HybridParser,
        enrichment_service: EnrichmentService,
        email_sender: EmailSender,
    ):
        """
        Initialize orchestrator.

        Args:
            scraper: Hybrid scraper for article extraction
            parser: Hybrid parser for investment extraction
            enrichment_service: Service for company enrichment
            email_sender: Email sender for reports
        """
        self.scraper = scraper
        self.parser = parser
        self.enrichment_service = enrichment_service
        self.email_sender = email_sender

        logger.info(
            "[Orchestrator] Initialized",
            extra={
                "scrapers": self.scraper.get_scraper_count(),
                "parsers": len(self.parser.get_available_methods()),
            }
        )

    async def process_investment_article(
        self,
        request: ProcessInvestmentRequest
    ) -> ProcessInvestmentResponse:
        """
        Process a TechCrunch investment article end-to-end.

        Args:
            request: Processing request

        Returns:
            ProcessInvestmentResponse with results

        Raises:
            Never raises - always returns response with appropriate status
        """
        request_id = str(uuid.uuid4())
        start_time = time.time()
        warnings = []
        errors = []

        logger.info(
            f"[Orchestrator] Processing request {request_id}",
            extra={
                "request_id": request_id,
                "url": str(request.techcrunch_url),
                "recipient": request.recipient_email,
            }
        )

        # ========================================================================
        # STEP 1: Scrape Article
        # ========================================================================
        try:
            logger.info(f"[Orchestrator] [{request_id}] Step 1: Scraping article...")
            article = await self.scraper.scrape(str(request.techcrunch_url))

            logger.info(
                f"[Orchestrator] [{request_id}] ✅ Scraping successful",
                extra={
                    "method": article.method,
                    "title": article.title,
                    "word_count": article.get_word_count(),
                }
            )

        except ScraperError as e:
            logger.error(f"[Orchestrator] [{request_id}] ❌ Scraping failed: {e}")
            errors.append(f"Scraping failed: {str(e)}")

            return ProcessInvestmentResponse(
                request_id=request_id,
                status="failed",
                article_title="Failed to scrape article",
                article_url=str(request.techcrunch_url),
                article_text=None,
                article_text_source=None,
                investments=[],
                scraping_method="failed",
                parsing_method="not_attempted",
                email_sent=False,
                email_error="Scraping failed",
                processing_time_seconds=time.time() - start_time,
                errors=errors,
                warnings=warnings,
            )

        # ========================================================================
        # STEP 2: Parse Investments
        # ========================================================================
        try:
            logger.info(f"[Orchestrator] [{request_id}] Step 2: Parsing investments...")
            investments = await self.parser.parse(article.text)

            logger.info(
                f"[Orchestrator] [{request_id}] ✅ Parsing successful",
                extra={
                    "method": self.parser.get_last_method_used(),
                    "investment_count": len(investments),
                }
            )

        except NoInvestmentsFoundError as e:
            logger.warning(f"[Orchestrator] [{request_id}] ⚠️ No investments found")
            warnings.append("No investments found in article")

            # Return partial success with no investments
            return ProcessInvestmentResponse(
                request_id=request_id,
                status="partial_success",
                article_title=article.title,
                article_url=str(request.techcrunch_url),
                article_published_date=article.published_date,
                article_text=article.text,
                article_text_source=str(article.method.value),
                investments=[],
                scraping_method=str(article.method),
                parsing_method=str(self.parser.get_last_method_used() or "attempted"),
                email_sent=False,
                email_error="No investments to report",
                processing_time_seconds=time.time() - start_time,
                errors=[],
                warnings=warnings,
            )

        except ParserError as e:
            logger.error(f"[Orchestrator] [{request_id}] ❌ Parsing failed: {e}")
            errors.append(f"Parsing failed: {str(e)}")

            return ProcessInvestmentResponse(
                request_id=request_id,
                status="failed",
                article_title=article.title,
                article_url=str(request.techcrunch_url),
                article_published_date=article.published_date,
                article_text=article.text,
                article_text_source=str(article.method.value),
                investments=[],
                scraping_method=str(article.method),
                parsing_method="failed",
                email_sent=False,
                email_error="Parsing failed",
                processing_time_seconds=time.time() - start_time,
                errors=errors,
                warnings=warnings,
            )

        # ========================================================================
        # STEP 3: Enrich Company Data
        # ========================================================================
        enriched_investments = []

        if not request.skip_enrichment:
            try:
                logger.info(
                    f"[Orchestrator] [{request_id}] Step 3: Enriching company data..."
                )

                # Extract company_links from article metadata (domain hints for Apollo)
                company_links = article.metadata.get("company_links", {})

                if company_links:
                    logger.info(
                        f"[Orchestrator] [{request_id}] Using {len(company_links)} extracted company domains",
                        extra={"company_links": company_links}
                    )
                else:
                    logger.warning(f"[Orchestrator] [{request_id}] No company domains available for enrichment")

                enriched_investments = await self.enrichment_service.enrich_investments(
                    investments,
                    company_links
                )

                # Get enrichment stats
                all_enrichments = {}
                for inv in enriched_investments:
                    if inv.investor_website or inv.investor_linkedin:
                        all_enrichments[inv.investor] = True
                    if inv.investee_website or inv.investee_linkedin:
                        all_enrichments[inv.investee] = True

                enrichment_rate = len(all_enrichments) / (len(investments) * 2) if investments else 0

                logger.info(
                    f"[Orchestrator] [{request_id}] ✅ Enrichment complete",
                    extra={
                        "enriched_count": len(all_enrichments),
                        "enrichment_rate": f"{enrichment_rate:.0%}",
                    }
                )

                if enrichment_rate < 0.5:
                    warnings.append(
                        f"Low enrichment rate: {enrichment_rate:.0%} of companies enriched"
                    )

            except Exception as e:
                logger.warning(
                    f"[Orchestrator] [{request_id}] ⚠️ Enrichment failed: {e}"
                )
                warnings.append(f"Enrichment failed: {str(e)}")

                # Convert to InvestmentDetail without enrichment
                from app.models.response import InvestmentDetail
                enriched_investments = [
                    InvestmentDetail(
                        investor=inv.investor,
                        investee=inv.investee,
                        funding_amount=inv.funding_amount,
                        round_type=inv.round_type,
                        confidence_score=inv.confidence_score,
                        additional_investors=inv.additional_investors,
                        date_announced=inv.date_announced,
                    )
                    for inv in investments
                ]
        else:
            # Skip enrichment
            logger.info(f"[Orchestrator] [{request_id}] Step 3: Skipping enrichment")
            from app.models.response import InvestmentDetail
            enriched_investments = [
                InvestmentDetail(
                    investor=inv.investor,
                    investee=inv.investee,
                    funding_amount=inv.funding_amount,
                    round_type=inv.round_type,
                    confidence_score=inv.confidence_score,
                    additional_investors=inv.additional_investors,
                    date_announced=inv.date_announced,
                )
                for inv in investments
            ]

        # ========================================================================
        # STEP 4: Send Email
        # ========================================================================
        email_sent = False
        email_error = None

        if not request.skip_email:
            try:
                logger.info(f"[Orchestrator] [{request_id}] Step 4: Sending email...")

                email_sent = await self.email_sender.send_investment_report(
                    recipient=request.recipient_email,
                    article_title=article.title,
                    article_url=str(request.techcrunch_url),
                    article_published_date=article.published_date,
                    investments=enriched_investments,
                    processing_time=time.time() - start_time,
                    scraping_method=str(article.method),
                    parsing_method=str(self.parser.get_last_method_used()),
                )

                logger.info(f"[Orchestrator] [{request_id}] ✅ Email sent successfully")

            except EmailError as e:
                logger.error(f"[Orchestrator] [{request_id}] ❌ Email sending failed: {e}")
                email_error = str(e)
                warnings.append(f"Email sending failed: {str(e)}")

            except Exception as e:
                logger.error(
                    f"[Orchestrator] [{request_id}] ❌ Unexpected email error: {e}"
                )
                email_error = str(e)
                warnings.append(f"Unexpected email error: {str(e)}")
        else:
            logger.info(f"[Orchestrator] [{request_id}] Step 4: Skipping email")

        # ========================================================================
        # STEP 5: Build Response
        # ========================================================================
        processing_time = time.time() - start_time

        # Determine status
        if errors:
            status = "failed"
        elif warnings or not email_sent:
            status = "partial_success"
        else:
            status = "success"

        response = ProcessInvestmentResponse(
            request_id=request_id,
            status=status,
            article_title=article.title,
            article_url=str(request.techcrunch_url),
            article_published_date=article.published_date,
            article_text=article.text,
            article_text_source=str(article.method.value),
            investments=enriched_investments,
            scraping_method=str(article.method),
            parsing_method=str(self.parser.get_last_method_used()),
            email_sent=email_sent,
            email_error=email_error,
            processing_time_seconds=round(processing_time, 2),
            warnings=warnings,
            errors=errors,
            metadata={
                "article_word_count": article.get_word_count(),
                "investment_count": len(investments),
            }
        )

        logger.info(
            f"[Orchestrator] [{request_id}] ✅ Processing complete",
            extra={
                "status": status,
                "processing_time": f"{processing_time:.2f}s",
                "investments_found": len(enriched_investments),
                "email_sent": email_sent,
            }
        )

        return response
