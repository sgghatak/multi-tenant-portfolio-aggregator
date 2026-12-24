import re
from typing import Optional, Any, Dict, List
from modules.models import CanonicalHolding, AssetClass, BrokerSource

# Strict 8 Canonical Asset Allocation Categories (shared across UI, email digest, and history store)
STRICT_8_CATEGORIES: List[Dict[str, str]] = [
    {"key": "INDIA_EQUITY", "name": "India Equity", "color": "#6366f1", "desc": "Direct Indian stocks (Zerodha / Dhan), Domestic MFs, Domestic Equity ETFs, NPS Scheme E"},
    {"key": "DEBT", "name": "Debt", "color": "#3b82f6", "desc": "EPF, Superannuation (SAF), PPF, Gratuity, Life Insurance, NPS Schemes C & G"},
    {"key": "FOREIGN_EQUITY", "name": "Foreign Equity", "color": "#ec4899", "desc": "US direct equities (Alpaca / INDmoney), UCITS ETFs, Global MFs (MON100, MAFANG)"},
    {"key": "COMMODITIES", "name": "Commodities", "color": "#f59e0b", "desc": "Gold ETFs (GOLDBEES), Silver ETFs (SILVERBEES), Sovereign Gold Bonds (SGB)"},
    {"key": "INDIA_REIT", "name": "India REIT", "color": "#10b981", "desc": "Indian Commercial Real Estate Investment Trusts (Embassy, Mindspace, Brookfield, Nexus)"},
    {"key": "CASH_BANK", "name": "Cash & Bank Balance", "color": "#14b8a6", "desc": "Liquid Bank Savings reserve + INDmoney USD & Paasa IBKR Cash Wallets"},
    {"key": "INDIA_INVIT", "name": "India InvIT", "color": "#8b5cf6", "desc": "Indian Infrastructure Investment Trusts (IndiGrid, IRB InvIT, Indus Infra, PowerGrid)"},
    {"key": "FOREIGN_REIT", "name": "Foreign REIT", "color": "#f97316", "desc": "Global Real Estate FoFs (PGIM Global Real Estate, Kotak International REIT) & UCITS Property ETFs (DPYA in Paasa / INDmoney IFSC)"},
]

NON_MARKET_SOURCES = frozenset({"EPF", "SUPERANNUATION", "PPF", "GRATUITY", "INSURANCE", "CASH"})


def _attr_str(h: Any, key: str, default: str = "") -> str:
    val = h.get(key, default) if isinstance(h, dict) else getattr(h, key, default)
    if hasattr(val, "value"):
        val = val.value
    return str(val or default).strip()


def map_to_strict_category(h: Any) -> str:
    """Classify a CanonicalHolding (or dict) into one of the 8 canonical categories,
    matching frontend/src/components/ChartsSection.jsx."""
    if not h:
        return "India Equity"

    source = _attr_str(h, "source").upper()
    ac = _attr_str(h, "asset_class").upper()
    sym = _attr_str(h, "symbol").upper()
    name = _attr_str(h, "name").upper()
    sc = _attr_str(h, "sub_category").upper()
    holding_id = _attr_str(h, "holding_id").upper()
    full = f"{sym} {name} {sc} {holding_id}"

    # 1. Cash & Bank Balance
    if (
        source == "CASH"
        or sym in ("CASH_SAVINGS", "INDMONEY_USD_WALLET", "PAASA_USD_WALLET")
        or holding_id == "CASH:BANK:SAVINGS"
        or "CASH & LIQUID RESERVES" in sc
    ):
        return "Cash & Bank Balance"

    # 2. Debt & NPS
    if source in ("EPF", "SUPERANNUATION", "PPF", "GRATUITY", "INSURANCE") or ac == "DEBT":
        return "Debt"
    if ac == "NPS":
        if "SCHEME E" in full or "SM008001" in full:
            return "India Equity"
        return "Debt"

    # 3. Commodities
    if (
        ac == "COMMODITIES"
        or any(k in sym for k in ("GOLDBEES", "SILVERBEES", "SILVERIETF"))
        or sym.startswith("SGB")
        or "GOLD" in full
        or "SILVER" in full
    ):
        return "Commodities"

    # Check International / Foreign flag
    is_intl = (
        ac == "INTERNATIONAL_MF"
        or "INTERNATIONAL" in full
        or "OVERSEAS" in full
        or "GLOBAL" in full
        or sym.startswith("LSE~")
        or source in ("INDMONEY", "PAASA", "PAISA")
    )

    sym_clean = sym.split("~")[-1].strip()
    is_reit_keyword = (
        "REIT" in full
        or "REAL ESTATE" in full
        or "PROPERTY" in full
        or "PRPTY" in full
        or sym_clean == "DPYA"
    )

    # 4. Foreign REIT
    if (
        (is_intl and is_reit_keyword)
        or "PGIM INDIA GLOBAL" in name
        or "KOTAK INTERNATIONAL REIT" in name
    ):
        return "Foreign REIT"

    # 5. India InvIT
    invit_keywords = (
        "INDIGRID", "IRBINVIT", "IRB INVIT", "INDUSINVIT", "INDUS INVIT",
        "BHINVIT", "BHARAT HIGHWAYS", "PGINVIT", "POWERGRID INVIT",
        "POWERGRID", "RIIT", "RAAJMARG", "ANANTAM", "CITIUS",
    )
    if any(k in full for k in invit_keywords):
        return "India InvIT"

    # 6. India REIT
    reit_keywords = ("EMBASSY", "MINDSPACE", "BROOKFIELD", "BIRET", "NEXUS", "NXST", "BAGMANE")
    if any(k in full for k in reit_keywords) or (ac == "REIT_INVIT" and not any(k in full for k in invit_keywords)):
        return "India REIT"

    # 7. Foreign Equity
    if (
        is_intl
        or sym.startswith("LSE~")
        or source in ("INDMONEY", "PAASA", "PAISA")
        or sym in ("MON100", "MAFANG")
        or ac == "INTERNATIONAL_MF"
    ):
        return "Foreign Equity"

    # 8. India Equity
    return "India Equity"

# Pre-defined known instruments
KNOWN_INSTRUMENTS = {
    # Commodities (Gold, Silver, etc.)
    "GOLDBEES": {
        "name": "Nippon India ETF Gold BeES",
        "asset_class": AssetClass.COMMODITIES,
        "amc": "Nippon India",
        "sub_category": "Gold ETF",
    },
    "SILVERBEES": {
        "name": "Nippon India ETF Silver BeES",
        "asset_class": AssetClass.COMMODITIES,
        "amc": "Nippon India",
        "sub_category": "Silver ETF",
    },
    "SILVERIETF": {
        "name": "ICICI Prudential Silver ETF",
        "asset_class": AssetClass.COMMODITIES,
        "amc": "ICICI Prudential",
        "sub_category": "Silver ETF",
    },
    "SILVER": {
        "name": "Silver ETF",
        "asset_class": AssetClass.COMMODITIES,
        "amc": "Commodity ETF",
        "sub_category": "Silver ETF",
    },
    "TATAGOLD": {
        "name": "Tata Gold ETF",
        "asset_class": AssetClass.COMMODITIES,
        "amc": "Tata",
        "sub_category": "Gold ETF",
    },
    "TATSILV": {
        "name": "Tata Silver ETF",
        "asset_class": AssetClass.COMMODITIES,
        "amc": "Tata",
        "sub_category": "Silver ETF",
    },

    # International MF & ETFs (US Tech, FANG, Nasdaq, Global)
    "MAFANG": {
        "name": "Mirae Asset NYSE FANG+ ETF",
        "asset_class": AssetClass.INTERNATIONAL_MF,
        "amc": "Mirae Asset",
        "sub_category": "International Equity (US Tech)",
    },
    "MON100": {
        "name": "Motilal Oswal Nasdaq 100 ETF",
        "asset_class": AssetClass.INTERNATIONAL_MF,
        "amc": "Motilal Oswal",
        "sub_category": "International Equity (US Tech)",
    },

    # Domestic ETFs
    "JUNIORBEES": {
        "name": "Nippon India Nifty Next 50 ETF (Junior BeES)",
        "asset_class": AssetClass.ETF,
        "amc": "Nippon India",
        "sub_category": "Index ETF (Large Cap)",
    },
    "NIFTYIETF": {
        "name": "ICICI Prudential Nifty 50 ETF",
        "asset_class": AssetClass.ETF,
        "amc": "ICICI Prudential",
        "sub_category": "Index ETF (Large Cap)",
    },
    "MID150BEES": {
        "name": "Nippon India Nifty Midcap 150 ETF",
        "asset_class": AssetClass.ETF,
        "amc": "Nippon India",
        "sub_category": "Index ETF (Mid Cap)",
    },
    "NEXT50IETF": {
        "name": "ICICI Prudential Nifty Next 50 ETF",
        "asset_class": AssetClass.ETF,
        "amc": "ICICI Prudential",
        "sub_category": "Index ETF (Large Cap)",
    },
    "NEXT50": {
        "name": "Nifty Next 50 ETF",
        "asset_class": AssetClass.ETF,
        "amc": "Index ETF",
        "sub_category": "Index ETF (Large Cap)",
    },
    "MIDCAPETF": {
        "name": "Mirae Asset / Nippon Nifty Midcap 150 ETF",
        "asset_class": AssetClass.ETF,
        "amc": "Index ETF",
        "sub_category": "Index ETF (Mid Cap)",
    },
    "MIDCAP": {
        "name": "Nifty Midcap 150 ETF",
        "asset_class": AssetClass.ETF,
        "amc": "Index ETF",
        "sub_category": "Index ETF (Mid Cap)",
    },
    "ICICIB22": {
        "name": "ICICI Prudential Bharat 22 ETF",
        "asset_class": AssetClass.ETF,
        "amc": "ICICI Prudential",
        "sub_category": "Thematic ETF (PSU)",
    },
    "METALIETF": {
        "name": "ICICI Prudential Nifty Metal ETF",
        "asset_class": AssetClass.ETF,
        "amc": "ICICI Prudential",
        "sub_category": "Sectoral ETF (Metal)",
    },
    "INF109KC19W1": {
        "name": "ICICI Prudential Nifty Metal ETF",
        "asset_class": AssetClass.ETF,
        "amc": "ICICI Prudential",
        "sub_category": "Sectoral ETF (Metal)",
    },
    "SBISENSEX": {
        "name": "SBI S&P BSE Sensex ETF",
        "asset_class": AssetClass.ETF,
        "amc": "SBI",
        "sub_category": "Index ETF (Sensex)",
    },
    "ALPHA": {
        "name": "Kotak Nifty Alpha 50 ETF",
        "asset_class": AssetClass.ETF,
        "amc": "Kotak",
        "sub_category": "Factor ETF (Alpha 50)",
    },
    "MOMENTUM50": {
        "name": "Motilal Oswal Nifty 200 Momentum 30 ETF",
        "asset_class": AssetClass.ETF,
        "amc": "Motilal Oswal",
        "sub_category": "Factor ETF (Momentum 30)",
    },
    "SMALLCAP": {
        "name": "Mirae Asset Nifty Smallcap 250 ETF",
        "asset_class": AssetClass.ETF,
        "amc": "Mirae Asset",
        "sub_category": "Index ETF (Smallcap 250)",
    },
    "HDFCNIFETF": {
        "name": "HDFC Nifty 50 ETF",
        "asset_class": AssetClass.ETF,
        "amc": "HDFC",
        "sub_category": "Index ETF (Large Cap)",
    },
    "ICICINXT50": {
        "name": "ICICI Prudential Nifty Next 50 ETF",
        "asset_class": AssetClass.ETF,
        "amc": "ICICI Prudential",
        "sub_category": "Index ETF (Large Cap)",
    },

    # REIT & InvIT
    "EMBASSY": {
        "name": "Embassy Office Parks REIT",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Embassy / Blackstone",
        "sub_category": "Commercial REIT",
    },
    "MINDSPACE": {
        "name": "Mindspace Business Parks REIT",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "K Raheja Corp",
        "sub_category": "Commercial REIT",
    },
    "BIRET": {
        "name": "Brookfield India Real Estate Trust (BIRET)",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Brookfield",
        "sub_category": "Commercial REIT",
    },
    "PGINVIT": {
        "name": "PowerGrid Infrastructure Investment Trust",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "PowerGrid",
        "sub_category": "Power Transmission InvIT",
    },
    "NXST": {
        "name": "Nexus Select Trust REIT",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Blackstone",
        "sub_category": "Retail Mall REIT",
    },
    "KRT": {
        "name": "Knowledge Realty Trust (KRT)",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Knowledge Realty",
        "sub_category": "Commercial REIT",
    },
    "KRT-RR": {
        "name": "Knowledge Realty Trust (KRT)",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Knowledge Realty",
        "sub_category": "Commercial REIT",
    },
    "INE1JAR25012": {
        "name": "Knowledge Realty Trust (KRT)",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Knowledge Realty",
        "sub_category": "Commercial REIT",
    },
    "ANANTAM": {
        "name": "Anantam Highways InvIT",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Infrastructure",
        "sub_category": "Roads & Highways InvIT",
    },
    "INDIGRID": {
        "name": "India Grid Trust",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Sterlite / KKR",
        "sub_category": "Power Transmission InvIT",
    },
    "IRBINVIT": {
        "name": "IRB InvIT Fund",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "IRB Infrastructure",
        "sub_category": "Infrastructure InvIT",
    },
    "INDUSINVIT": {
        "name": "Bharat Highways InvIT (Indus Infra Trust)",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Indus Infra / Bharat Highways",
        "sub_category": "Infrastructure InvIT",
    },
    "BHINVIT": {
        "name": "Bharat Highways InvIT (Indus Infra Trust)",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Indus Infra / Bharat Highways",
        "sub_category": "Infrastructure InvIT",
    },
    "INE0NHL23019": {
        "name": "Bharat Highways InvIT (Indus Infra Trust)",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Indus Infra / Bharat Highways",
        "sub_category": "Infrastructure InvIT",
    },
    "BAGMANE": {
        "name": "Bagmane Commercial REIT / Trust",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Commercial Real Estate",
        "sub_category": "Commercial REIT",
    },
        "RIIT": {
        "name": "Raajmarg Infra Investment Trust",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Raajmarg Infra (NHAI)",
        "sub_category": "Roads & Highways InvIT",
    },
    "INE2PB023011": {
        "name": "Raajmarg Infra Investment Trust",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Raajmarg Infra (NHAI)",
        "sub_category": "Roads & Highways InvIT",
    },
    "CITIUSINVT": {
        "name": "Citius Real Estate InvIT",
        "asset_class": AssetClass.REIT_INVIT,
        "amc": "Real Estate",
        "sub_category": "Real Estate InvIT",
    },

    # Direct Equity Stocks
    "RELIANCE": {
        "name": "Reliance Industries Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Reliance Group",
        "sub_category": "Energy & Tech",
    },
    "INE002A01018": {
        "name": "Reliance Industries Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Reliance Group",
        "sub_category": "Energy & Tech",
    },
    "SBIN": {
        "name": "State Bank of India",
        "asset_class": AssetClass.EQUITY,
        "amc": "SBI Group",
        "sub_category": "PSU Banking",
    },
    "INE062A01020": {
        "name": "State Bank of India",
        "asset_class": AssetClass.EQUITY,
        "amc": "SBI Group",
        "sub_category": "PSU Banking",
    },
    "CCAVENUE": {
        "name": "Infibeam Avenues (CCAvenue)",
        "asset_class": AssetClass.EQUITY,
        "amc": "Infibeam Group",
        "sub_category": "Fintech & Payments",
    },
    "INE483S01038": {
        "name": "Infibeam Avenues (CCAvenue)",
        "asset_class": AssetClass.EQUITY,
        "amc": "Infibeam Group",
        "sub_category": "Fintech & Payments",
    },
    "ADROITIND": {
        "name": "Adroit Infotech Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Adroit",
        "sub_category": "IT & Software",
    },
    "INE505M01015": {
        "name": "Adroit Infotech Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Adroit",
        "sub_category": "IT & Software",
    },
    "SBIFUNDS": {
        "name": "SBI Funds Management Limited",
        "asset_class": AssetClass.EQUITY,
        "amc": "SBI Mutual Fund",
        "sub_category": "Asset Management (IPO Allotment)",
    },
    "INE640G01020": {
        "name": "SBI Funds Management Limited",
        "asset_class": AssetClass.EQUITY,
        "amc": "SBI Mutual Fund",
        "sub_category": "Asset Management (IPO Allotment)",
    },
    "HORIZONIND": {
        "name": "Horizon Infrastructure Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Infrastructure",
        "sub_category": "Infrastructure",
    },
    "INE685T01010": {
        "name": "Horizon Infrastructure Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Infrastructure",
        "sub_category": "Infrastructure",
    },
    "NSE": {
        "name": "National Stock Exchange of India",
        "asset_class": AssetClass.EQUITY,
        "amc": "Exchange",
        "sub_category": "Financial Exchanges",
    },
    "INE721I01024": {
        "name": "National Stock Exchange of India",
        "asset_class": AssetClass.EQUITY,
        "amc": "Exchange",
        "sub_category": "Financial Exchanges",
    },
    "ICICIAMC": {
        "name": "ICICI Prudential Asset Management Co.",
        "asset_class": AssetClass.EQUITY,
        "amc": "ICICI Group",
        "sub_category": "Asset Management",
    },
    "INE346A01027": {
        "name": "ICICI Prudential Asset Management Co.",
        "asset_class": AssetClass.EQUITY,
        "amc": "ICICI Group",
        "sub_category": "Asset Management",
    },
    "TRUALT": {
        "name": "TruAlt Bioenergy Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Energy",
        "sub_category": "Biofuels",
    },
    "INE0MWH01014": {
        "name": "TruAlt Bioenergy Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Energy",
        "sub_category": "Biofuels",
    },
    "FRACTAL": {
        "name": "Fractal Analytics Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "AI & Analytics",
        "sub_category": "AI & Big Data Analytics",
    },
    "INE212S01015": {
        "name": "Fractal Analytics Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "AI & Analytics",
        "sub_category": "AI & Big Data Analytics",
    },
    "JPL": {
        "name": "Jio Platforms Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Reliance Group",
        "sub_category": "Telecom & Digital Platforms",
    },
    "INE0BJO01010": {
        "name": "Jio Platforms Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Reliance Group",
        "sub_category": "Telecom & Digital Platforms",
    },
    "KANOHAR": {
        "name": "Kanohar Electricals Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Electrical Equipment",
        "sub_category": "Power Transformers & Substation EPC",
    },
    "INE877D01025": {
        "name": "Kanohar Electricals Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Electrical Equipment",
        "sub_category": "Power Transformers & Substation EPC",
    },
    "RENTOMOJO": {
        "name": "Rentomojo Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Consumer Tech",
        "sub_category": "Furniture & Appliance Rental",
    },
    "INE08T701025": {
        "name": "Rentomojo Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Consumer Tech",
        "sub_category": "Furniture & Appliance Rental",
    },
    "STYL": {
        "name": "Seshaasai Technologies Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Payment Tech",
        "sub_category": "Smart Cards & IoT BFSI Solutions",
    },
    "INE04VU01023": {
        "name": "Seshaasai Technologies Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Payment Tech",
        "sub_category": "Smart Cards & IoT BFSI Solutions",
    },
    "BONFIG": {
        "name": "Bonfiglioli Transmissions Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Industrial Products",
        "sub_category": "Gearboxes & Industrial Transmissions",
    },
    "INE28SO01013": {
        "name": "Bonfiglioli Transmissions Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Industrial Products",
        "sub_category": "Gearboxes & Industrial Transmissions",
    },
    "BHARAT": {
        "name": "Bharat Bhushan Finance & Commodity Brokers Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Financial Services",
        "sub_category": "NBFC & Broking",
    },
    "INE900A01013": {
        "name": "Bharat Bhushan Finance & Commodity Brokers Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Financial Services",
        "sub_category": "NBFC & Broking",
    },
    "COALINDIA": {
        "name": "Coal India Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Coal India / PSU",
        "sub_category": "Mining & Minerals",
    },
    "INE522F01014": {
        "name": "Coal India Ltd",
        "asset_class": AssetClass.EQUITY,
        "amc": "Coal India / PSU",
        "sub_category": "Mining & Minerals",
    },
}

# SGB tranche name mapping
SGB_NAMES = {
    "SGBJUN27": "Sovereign Gold Bond June 2027 (Series I)",
    "SGBDC27VII": "Sovereign Gold Bond Dec 2027 (Series VII)",
    "SGBJ28VIII": "Sovereign Gold Bond Jan 2028 (Series VIII)",
    "SGBFEB28IX": "Sovereign Gold Bond Feb 2028 (Series IX)",
    "SGBMAR28X": "Sovereign Gold Bond Mar 2028 (Series X)",
    "SGBMAY28": "Sovereign Gold Bond May 2028 (Series I)",
    "SGBAUG28V": "Sovereign Gold Bond Aug 2028 (Series V)",
    "SGBSEP28VI": "Sovereign Gold Bond Sep 2028 (Series VI)",
    "SGBOC28VII": "Sovereign Gold Bond Oct 2028 (Series VII)",
    "SGBN28VIII": "Sovereign Gold Bond Nov 2028 (Series VIII)",
    "SGBJAN30IX": "Sovereign Gold Bond Jan 2030 (Series IX)",
    "SGBMAR30X": "Sovereign Gold Bond Mar 2030 (Series X)",
    "SGBDE30III": "Sovereign Gold Bond Dec 2030 (Series III)",
    "SGBSEP31II": "Sovereign Gold Bond Sep 2031 (Series II)",
    "SGBDE31III": "Sovereign Gold Bond Dec 2031 (Series III)",
    "SGBFEB32IV": "Sovereign Gold Bond Feb 2032 (Series IV)",
}

# AMC detection patterns
AMC_PATTERNS = [
    (r"\b(MIRAE\s*ASSET|MIRAE)\b", "Mirae Asset"),
    (r"\b(CANARA\s*ROBECO)\b", "Canara Robeco"),
    (r"\b(HDFC)\b", "HDFC"),
    (r"\b(ICICI\s*PRUDENTIAL|ICICI\s*PRU|ICICI)\b", "ICICI Prudential"),
    (r"\b(SBI)\b", "SBI"),
    (r"\b(PARAG\s*PARIKH|PPFAS)\b", "Parag Parikh"),
    (r"\b(QUANT)\b", "Quant"),
    (r"\b(NIPPON\s*INDIA|NIPPON)\b", "Nippon India"),
    (r"\b(MOTILAL\s*OSWAL|MO\b)", "Motilal Oswal"),
    (r"\b(EDELWEISS)\b", "Edelweiss"),
    (r"\b(FRANKLIN\s*TEMPLETON|FRANKLIN)\b", "Franklin Templeton"),
    (r"\b(HSBC)\b", "HSBC"),
    (r"\b(INVESCO)\b", "Invesco"),
    (r"\b(KOTAK)\b", "Kotak"),
    (r"\b(NAVI)\b", "Navi"),
    (r"\b(PGIM\s*INDIA|PGIM)\b", "PGIM India"),
    (r"\b(DSP)\b", "DSP"),
    (r"\b(WHITE\s*OAK|WHITEOAK)\b", "WhiteOak Capital"),
    (r"\b(AXIS)\b", "Axis"),
    (r"\b(TATA)\b", "Tata"),
    (r"\b(UTI)\b", "UTI"),
    (r"\b(BANDHAN|IDFC)\b", "Bandhan"),
    (r"\b(ADITYA\s*BIRLA|ABSL)\b", "Aditya Birla Sun Life"),
    (r"\b(SUNDARAM)\b", "Sundaram"),
    (r"\b(BROOKFIELD)\b", "Brookfield"),
    (r"\b(EMBASSY)\b", "Embassy / Blackstone"),
    (r"\b(K\s*RAHEJA|MINDSPACE)\b", "K Raheja Corp"),
    (r"\b(POWERGRID)\b", "PowerGrid"),
    (r"\b(BLACKSTONE)\b", "Blackstone"),
]

# Keywords identifying International / Global Funds
INTERNATIONAL_KEYWORDS = [
    r"\bGLOBAL\b",
    r"\bOVERSEAS\b",
    r"\bOFF[\s-]*SHORE\b",
    r"\bUS\b",
    r"\bUSA\b",
    r"\bNASDAQ\b",
    r"\bS\s*(&|AND)\s*P\s*500\b",
    r"\bTAIWAN\b",
    r"\bJAPAN\b",
    r"\bASEAN\b",
    r"\bGREATER\s*CHINA\b",
    r"\bCHINA\b",
    r"\bASIAN\b",
    r"\bASIA\s*PACIFIC\b",
    r"\bEUROPE\b",
    r"\bPAN\s*EUROPEAN\b",
    r"\bEMERGING\s*MARKETS\b",
    r"\bDEVELOPED\s*MARKET\b",
    r"\bELECTRIC\s*(&|AND)\s*AUTONOMOUS\b",
    r"\bEV\b",
    r"\bFANG\b",
    r"\bINTERNATIONAL\b",
]

# Keywords identifying Commodities
COMMODITY_KEYWORDS = [
    r"\bGOLD\b",
    r"\bSILVER\b",
    r"\bSGB",
    r"\bCOMMODITY\b",
    r"\bSOVEREIGN\b",
]

# Keywords identifying REIT & InvIT
REIT_KEYWORDS = [
    r"\bREIT\b",
    r"\bREITS\b",
    r"\bINVIT\b",
    r"\bRIIT\b",
    r"\bRAAJMARG\b",
    r"\bREAL\s*ESTATE\b",
    r"\bCOMMERCIAL\s*REAL\b",
    r"\bINDIGRID\b",
    r"\bIRBINVIT\b",
    r"\bINDUSINVIT\b",
    r"\bEMBASSY\b",
    r"\bMINDSPACE\b",
    r"\bBROOKFIELD\b",
    r"\bBIRET\b",
    r"\bPOWERGRID\b",
    r"\bPGINVIT\b",
    r"\bNXST\b",
    r"\bKRT\b",
    r"\bBAGMANE\b",
    r"\bCITIUS\b",
]


def detect_amc(text: str) -> Optional[str]:
    """Extract AMC / Fund House from text."""
    if not text:
        return None
    upper = text.upper()
    for pattern, name in AMC_PATTERNS:
        if re.search(pattern, upper):
            return name
    return None


def categorize_holding(holding: CanonicalHolding) -> CanonicalHolding:
    if holding.source == BrokerSource.INDMONEY:
        if "WALLET" in holding.symbol or "CASH" in holding.symbol:
            holding.asset_class = AssetClass.DEBT
            if not holding.sub_category:
                holding.sub_category = "Cash & Liquid Reserves (USD Wallet)"
            return holding
        if not holding.sub_category:
            if "LSE~" in holding.symbol:
                holding.sub_category = "International UCITS ETF (LSE / INDmoney)"
            else:
                holding.sub_category = "US Equities & ETFs (Alpaca / INDmoney)"
        return holding

    if holding.source == BrokerSource.INSURANCE or holding.symbol == "INSURANCE_PORTFOLIO":
        holding.asset_class = AssetClass.DEBT
        if not holding.sub_category:
            holding.sub_category = "Fixed Income - Insurance (LIC, Tata & Max Life)"
        return holding
    if holding.source == BrokerSource.CASH or holding.symbol == "CASH_SAVINGS":
        holding.asset_class = AssetClass.DEBT
        if not holding.sub_category:
            holding.sub_category = "Cash & Liquid Reserves (Savings)"
        return holding
    if holding.source == BrokerSource.GRATUITY or holding.symbol == "GRATUITY_TCS":
        holding.asset_class = AssetClass.DEBT
        if not holding.sub_category:
            holding.sub_category = "Defined Benefit Retiral (Statutory Gratuity)"
        return holding
    if holding.source == BrokerSource.PPF or holding.symbol == "PPF_SBI":
        holding.asset_class = AssetClass.DEBT
        if not holding.sub_category:
            holding.sub_category = "Government Guaranteed Small Savings (PPF)"
        return holding
    if holding.source == BrokerSource.SUPERANNUATION or holding.symbol == "SAF_TCS":
        holding.asset_class = AssetClass.DEBT
        if not holding.sub_category:
            holding.sub_category = "Corporate Superannuation Fund (SAF / LIC)"
        return holding
    if holding.asset_class == AssetClass.DEBT or holding.source == BrokerSource.EPF:
        holding.asset_class = AssetClass.DEBT
        if not holding.sub_category:
            holding.sub_category = "Statutory Provident Fund (EPF + VPF)"
        return holding
    if holding.asset_class == AssetClass.NPS or holding.source == BrokerSource.NPS:
        holding.asset_class = AssetClass.NPS
        if not holding.sub_category:
            holding.sub_category = "National Pension System"
        return holding
    """
    Enriches holding into one of the 6 core user categories:
    - EQUITY (Direct Stocks)
    - ETF (Domestic Index / Sectoral ETFs)
    - REIT_INVIT (Real Estate & Infrastructure Trusts)
    - COMMODITIES (Gold, Silver, SGB)
    - DOMESTIC_MF (Indian Mutual Funds)
    - INTERNATIONAL_MF (Global, US, Off-shore Mutual Funds & Global ETFs)
    """
    sym_upper = (holding.symbol or "").strip().upper()
    base_sym = re.sub(r'-(RR|IV|GB)$', '', sym_upper)
    full_text = f"{holding.name or ''} {holding.symbol or ''} {holding.source_account or ''}".upper()

    # 1. Exact or base matches in KNOWN_INSTRUMENTS
    match_sym = (
        sym_upper if sym_upper in KNOWN_INSTRUMENTS
        else (base_sym if base_sym in KNOWN_INSTRUMENTS
        else (holding.isin if holding.isin and holding.isin in KNOWN_INSTRUMENTS else None))
    )
    if match_sym:
        info = KNOWN_INSTRUMENTS[match_sym]
        holding.name = info["name"]
        holding.asset_class = info["asset_class"]
        holding.amc = info.get("amc")
        holding.sub_category = info.get("sub_category")
        return holding

    # 2. Sovereign Gold Bonds (SGB) from Zerodha or Dhan
    if base_sym.startswith("SGB"):
        holding.asset_class = AssetClass.COMMODITIES
        holding.sub_category = "Sovereign Gold Bond (SGB)"
        holding.name = SGB_NAMES.get(base_sym, f"Sovereign Gold Bond ({base_sym})")
        holding.amc = "Reserve Bank of India (RBI)"
        return holding

    # 3. Extract AMC
    holding.amc = detect_amc(full_text) or holding.amc

    # 4. Check for Commodities (Gold / Silver / SGB)
    if any(re.search(pat, full_text) for pat in COMMODITY_KEYWORDS):
        holding.asset_class = AssetClass.COMMODITIES
        holding.sub_category = "Commodity (Gold / Silver)"
        return holding

    # 5. Check for REIT / InvIT
    if any(re.search(pat, full_text) for pat in REIT_KEYWORDS):
        # If it is also an international fund (FoF / Overseas / Global)
        if any(re.search(pat, full_text) for pat in INTERNATIONAL_KEYWORDS):
            holding.asset_class = AssetClass.INTERNATIONAL_MF
            holding.sub_category = "International REIT Fund"
            return holding
        holding.asset_class = AssetClass.REIT_INVIT
        holding.sub_category = "REIT / InvIT"
        return holding

    # 5b. Guard: Direct US/Overseas UCITS & ETFs from INDmoney or Paasa
    is_overseas_broker = holding.source in (BrokerSource.INDMONEY, BrokerSource.PAASA) or holding.currency in ("USD", "EUR", "GBP") or "UCITS" in full_text
    if is_overseas_broker:
        if "ETF" in full_text or "UCITS" in full_text or sym_upper.startswith("LSE~"):
            holding.asset_class = AssetClass.ETF
            holding.sub_category = "UCITS Global ETF (LSE/IFSC)" if "UCITS" in full_text else "US ETF"
        else:
            holding.asset_class = getattr(AssetClass, "US_EQUITY", AssetClass.EQUITY)
            holding.sub_category = "US Direct Stock"
        return holding

    # 6. Check for Mutual Funds vs Direct Equity / ETF
    is_mf_source = holding.source in (BrokerSource.CAMS, BrokerSource.KFINTECH)
    is_mf_text = "MUTUAL FUND" in full_text or "PLAN" in full_text or "GROWTH" in full_text or "DIRECT" in full_text

    if is_mf_source or is_mf_text:
        # Check if International vs Domestic MF
        if any(re.search(pat, full_text) for pat in INTERNATIONAL_KEYWORDS):
            holding.asset_class = AssetClass.INTERNATIONAL_MF
            holding.sub_category = "International / Overseas Fund"
        else:
            holding.asset_class = AssetClass.DOMESTIC_MF
            holding.sub_category = "Domestic Equity / Hybrid Fund"
        return holding

    # 7. Check for Domestic ETFs (explicit symbols or exchange-traded mutual fund units starting with INF)
    is_broker_etf = (holding.source in (BrokerSource.ZERODHA, BrokerSource.DHAN)) and bool(holding.isin and holding.isin.startswith("INF"))
    if "ETF" in sym_upper or sym_upper.endswith("BEES") or is_broker_etf:
        if any(re.search(pat, full_text) for pat in INTERNATIONAL_KEYWORDS):
            holding.asset_class = AssetClass.INTERNATIONAL_MF
            holding.sub_category = "International ETF"
        else:
            holding.asset_class = AssetClass.ETF
            holding.sub_category = "Domestic Index / Factor ETF"
        return holding

    # 8. Default for broker holdings: Direct Equity
    holding.asset_class = AssetClass.EQUITY
    holding.sub_category = "Direct Equity Stock"
    return holding
