import sys
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from loguru import logger
from rich.console import Console
from rich.table import Table

from modules.config import settings
from modules.connectors.dhan import DhanConnector
from modules.connectors.kite import KiteConnector
from modules.connectors.cams_kfintech import CamsKfintechConnector
from modules.aggregator import PortfolioAggregator
from modules.ai.copilot import GenAIPortfolioCopilot

console = Console()


def print_portfolio_table(portfolio):
    table = Table(title="📊 Aggregated Multi-Broker Portfolio Holdings")
    table.add_column("Source", style="cyan", no_wrap=True)
    table.add_column("Symbol", style="bold green")
    table.add_column("Asset Class", style="magenta")
    table.add_column("Qty", justify="right")
    table.add_column("Avg Price", justify="right")
    table.add_column("LTP", justify="right")
    table.add_column("Invested (₹)", justify="right")
    table.add_column("Current (₹)", justify="right")
    table.add_column("P&L (₹)", justify="right")
    table.add_column("P&L (%)", justify="right")

    for h in portfolio.holdings:
        pnl_style = "green" if h.unrealized_pnl >= 0 else "red"
        table.add_row(
            h.source.value,
            h.symbol,
            h.asset_class.value,
            f"{h.quantity:g}",
            f"₹{h.average_price:,.2f}",
            f"₹{h.current_price:,.2f}",
            f"₹{h.invested_value:,.2f}",
            f"₹{h.current_value_inr:,.2f}",
            f"[{pnl_style}]₹{h.unrealized_pnl:+,.2f}[/{pnl_style}]",
            f"[{pnl_style}]{h.pnl_percentage:+.2f}%[/{pnl_style}]",
        )

    console.print(table)
    console.print(
        f"\n[bold]Total Invested:[/bold] ₹{portfolio.total_invested_inr:,.2f}  |  "
        f"[bold]Current Value:[/bold] ₹{portfolio.total_current_value_inr:,.2f}  |  "
        f"[bold]Total P&L:[/bold] ₹{portfolio.total_unrealized_pnl_inr:+,.2f} ({portfolio.total_pnl_percentage:+.2f}%)\n"
    )


def main():
    logger.info("Initializing multi-tenant-portfolio-aggregator...")

    # Active connectors
    connectors = [
        DhanConnector(),
        KiteConnector(),
        CamsKfintechConnector(),
        # IndmoneyConnector(),
    ]

    aggregator = PortfolioAggregator(connectors=connectors)
    portfolio = aggregator.sync_all()

    if not portfolio.holdings:
        logger.warning("No holdings found. Ensure broker credentials are set in .env")
        console.print("[yellow]Tip: Copy .env.example to .env and configure your broker API keys.[/yellow]")
        return

    print_portfolio_table(portfolio)

    # Optional GenAI analysis if configured
    if settings.GEMINI_API_KEY:
        logger.info("Running GenAI Copilot analysis...")
        copilot = GenAIPortfolioCopilot()
        analysis = copilot.analyze_portfolio(portfolio)
        console.print("\n[bold cyan]🤖 GenAI Portfolio Analysis:[/bold cyan]")
        console.print(analysis)


if __name__ == "__main__":
    main()
