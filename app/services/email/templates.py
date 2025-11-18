"""
Email HTML templates for investment reports

Provides clean, professional HTML email templates for sending
investment data to users.
"""
from typing import List
from app.models.response import InvestmentDetail


def generate_investment_email(
    article_title: str,
    article_url: str,
    article_published_date: str,
    investments: List[InvestmentDetail],
    processing_time: float,
    scraping_method: str,
    parsing_method: str,
) -> str:
    """
    Generate HTML email for investment report.

    Args:
        article_title: Article title
        article_url: Article URL
        article_published_date: Publication date
        investments: List of investment details
        processing_time: Processing time in seconds
        scraping_method: Method used for scraping
        parsing_method: Method used for parsing

    Returns:
        HTML email content
    """
    # Generate investment rows
    investment_rows = ""
    for idx, inv in enumerate(investments, 1):
        confidence_color = _get_confidence_color(inv.confidence_score)
        confidence_percent = f"{inv.confidence_score * 100:.0f}%"

        investment_rows += f"""
        <tr style="border-bottom: 1px solid #e0e0e0;">
            <td style="padding: 12px; text-align: center; color: #666;">{idx}</td>
            <td style="padding: 12px;">
                <strong>{inv.investor}</strong>
                {_format_links(inv.investor_website, inv.investor_linkedin)}
            </td>
            <td style="padding: 12px;">
                <strong>{inv.investee}</strong>
                {_format_links(inv.investee_website, inv.investee_linkedin)}
            </td>
            <td style="padding: 12px; text-align: center;">
                {inv.funding_amount or '<span style="color: #999;">N/A</span>'}
            </td>
            <td style="padding: 12px; text-align: center;">
                {inv.round_type or '<span style="color: #999;">N/A</span>'}
            </td>
            <td style="padding: 12px; text-align: center;">
                <span style="color: {confidence_color}; font-weight: 600;">
                    {confidence_percent}
                </span>
            </td>
        </tr>
        """

    html = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Investment Report</title>
    </head>
    <body style="margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; background-color: #f5f5f5;">
        <div style="max-width: 800px; margin: 0 auto; background-color: #ffffff;">
            <!-- Header -->
            <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 40px 20px; text-align: center;">
                <h1 style="color: #ffffff; margin: 0; font-size: 28px; font-weight: 700;">
                    📊 Investment Report
                </h1>
                <p style="color: #ffffff; margin: 10px 0 0 0; opacity: 0.9; font-size: 14px;">
                    Powered by Investment Parser API
                </p>
            </div>

            <!-- Article Info -->
            <div style="padding: 30px 20px; border-bottom: 3px solid #f0f0f0;">
                <h2 style="margin: 0 0 15px 0; color: #333; font-size: 22px;">
                    {article_title}
                </h2>
                <div style="color: #666; font-size: 14px; line-height: 1.6;">
                    <p style="margin: 5px 0;">
                        <strong>Source:</strong>
                        <a href="{article_url}" style="color: #667eea; text-decoration: none;">
                            View Article
                        </a>
                    </p>
                    {f'<p style="margin: 5px 0;"><strong>Published:</strong> {article_published_date}</p>' if article_published_date else ''}
                    <p style="margin: 5px 0;">
                        <strong>Investments Found:</strong> {len(investments)}
                    </p>
                </div>
            </div>

            <!-- Investments Table -->
            <div style="padding: 30px 20px;">
                <h3 style="margin: 0 0 20px 0; color: #333; font-size: 18px;">
                    Investment Details
                </h3>

                {_generate_no_investments_message() if not investments else f'''
                <table style="width: 100%; border-collapse: collapse; background-color: #fff; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
                    <thead>
                        <tr style="background-color: #f8f9fa;">
                            <th style="padding: 12px; text-align: center; color: #666; font-weight: 600; border-bottom: 2px solid #e0e0e0;">#</th>
                            <th style="padding: 12px; text-align: left; color: #666; font-weight: 600; border-bottom: 2px solid #e0e0e0;">Investor</th>
                            <th style="padding: 12px; text-align: left; color: #666; font-weight: 600; border-bottom: 2px solid #e0e0e0;">Investee</th>
                            <th style="padding: 12px; text-align: center; color: #666; font-weight: 600; border-bottom: 2px solid #e0e0e0;">Amount</th>
                            <th style="padding: 12px; text-align: center; color: #666; font-weight: 600; border-bottom: 2px solid #e0e0e0;">Round</th>
                            <th style="padding: 12px; text-align: center; color: #666; font-weight: 600; border-bottom: 2px solid #e0e0e0;">Confidence</th>
                        </tr>
                    </thead>
                    <tbody>
                        {investment_rows}
                    </tbody>
                </table>
                '''}
            </div>

            <!-- Metadata -->
            <div style="padding: 20px; background-color: #f8f9fa; border-top: 1px solid #e0e0e0;">
                <p style="margin: 0; color: #666; font-size: 12px; text-align: center;">
                    Processing Time: {processing_time:.2f}s |
                    Scraping: {scraping_method} |
                    Parsing: {parsing_method}
                </p>
            </div>

            <!-- Footer -->
            <div style="padding: 30px 20px; text-align: center; background-color: #2d3748; color: #ffffff;">
                <p style="margin: 0 0 10px 0; font-size: 14px;">
                    Generated with <strong>Claude Code</strong>
                </p>
                <p style="margin: 0; font-size: 12px; opacity: 0.8;">
                    Investment Parser API v1.0.0
                </p>
            </div>
        </div>
    </body>
    </html>
    """

    return html


def _format_links(website: str, linkedin: str) -> str:
    """Format website and LinkedIn links"""
    links = []

    if website:
        links.append(
            f'<a href="{website}" style="color: #667eea; text-decoration: none; font-size: 12px;">🌐 Web</a>'
        )

    if linkedin:
        links.append(
            f'<a href="{linkedin}" style="color: #0077b5; text-decoration: none; font-size: 12px;">💼 LinkedIn</a>'
        )

    if links:
        return f'<div style="margin-top: 4px;">{" | ".join(links)}</div>'

    return ""


def _get_confidence_color(confidence: float) -> str:
    """Get color based on confidence score"""
    if confidence >= 0.8:
        return "#10b981"  # Green
    elif confidence >= 0.6:
        return "#f59e0b"  # Orange
    else:
        return "#ef4444"  # Red


def _generate_no_investments_message() -> str:
    """Generate message when no investments found"""
    return """
    <div style="padding: 40px; text-align: center; background-color: #f8f9fa; border-radius: 8px;">
        <p style="color: #666; font-size: 16px; margin: 0;">
            ⚠️ No investments were found in this article.
        </p>
        <p style="color: #999; font-size: 14px; margin: 10px 0 0 0;">
            This article may not contain investment announcements or the parsing confidence was too low.
        </p>
    </div>
    """


def generate_plain_text_email(
    article_title: str,
    article_url: str,
    investments: List[InvestmentDetail],
) -> str:
    """
    Generate plain text email (fallback for clients that don't support HTML).

    Args:
        article_title: Article title
        article_url: Article URL
        investments: List of investment details

    Returns:
        Plain text email content
    """
    text = f"""
INVESTMENT REPORT
{'=' * 60}

Article: {article_title}
URL: {article_url}

Investments Found: {len(investments)}

{'=' * 60}
"""

    if not investments:
        text += "\nNo investments were found in this article.\n"
    else:
        for idx, inv in enumerate(investments, 1):
            text += f"""
#{idx}
Investor: {inv.investor}
Investee: {inv.investee}
Amount: {inv.funding_amount or 'N/A'}
Round: {inv.round_type or 'N/A'}
Confidence: {inv.confidence_score * 100:.0f}%
"""
            if inv.investor_website or inv.investor_linkedin:
                text += f"Investor Links: "
                if inv.investor_website:
                    text += f"Web: {inv.investor_website} "
                if inv.investor_linkedin:
                    text += f"LinkedIn: {inv.investor_linkedin}"
                text += "\n"

            if inv.investee_website or inv.investee_linkedin:
                text += f"Investee Links: "
                if inv.investee_website:
                    text += f"Web: {inv.investee_website} "
                if inv.investee_linkedin:
                    text += f"LinkedIn: {inv.investee_linkedin}"
                text += "\n"

            text += "-" * 60 + "\n"

    text += """
---
Generated by Investment Parser API
Powered by Claude Code
"""

    return text
