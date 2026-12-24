"""Curated Profiles & Look-Through Intelligence for Indian Domestic & Foreign ETFs.

Contains underlying holdings, benchmark indices, expense ratios (TER), and sector distributions
for all listed Indian domestic ETFs (Nifty 50, Junior BeES, Midcap 150, Sensex, Bharat 22,
Gold BeES, Silver BeES, Momentum 30, Alpha 50, Smallcap 250) and Foreign ETFs on NSE/BSE (MON100, MAFANG, etc.).
"""

from typing import Dict, Any, List, Optional
import re

INDIAN_ETF_PROFILES: Dict[str, Dict[str, Any]] = {
    # 1. ICICI Prudential Nifty 50 ETF
    "INF109K012R6": {
        "symbol": "NIFTYIETF",
        "isin": "INF109K012R6",
        "name": "ICICI Prudential Nifty 50 ETF",
        "category": "Indian Domestic Large-Cap ETF",
        "benchmark": "Nifty 50 Total Return Index (TRI)",
        "ter": "0.03%",
        "domicile": "India (NSE/BSE)",
        "description": "India's premier bluechip benchmark ETF tracking the 50 largest and most liquid Indian corporations across 13 industrial sectors.",
        "top_holdings": [
            {"company_name": "HDFC Bank Ltd", "weight_pct": 10.378, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "ICICI Bank Ltd", "weight_pct": 9.05, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Reliance Industries Ltd", "weight_pct": 7.582, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Bharti Airtel Ltd", "weight_pct": 5.105, "sector": "Technology", "nature": "EQUITY"},
            {"company_name": "Larsen & Toubro Ltd", "weight_pct": 4.204, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "State Bank of India", "weight_pct": 3.788, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Axis Bank Ltd", "weight_pct": 3.367, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Infosys Ltd", "weight_pct": 3.354, "sector": "Technology", "nature": "EQUITY"},
            {"company_name": "Kotak Mahindra Bank Ltd", "weight_pct": 2.934, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Mahindra & Mahindra Ltd", "weight_pct": 2.518, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "Bajaj Finance Ltd", "weight_pct": 2.501, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "ITC Ltd", "weight_pct": 2.42, "sector": "Consumer Staples", "nature": "EQUITY"},
            {"company_name": "Zomato Ltd", "weight_pct": 2.215, "sector": "Technology", "nature": "EQUITY"},
            {"company_name": "Tata Consultancy Services Ltd", "weight_pct": 2.0, "sector": "Technology", "nature": "EQUITY"},
            {"company_name": "Sun Pharmaceutical Industries Ltd", "weight_pct": 1.838, "sector": "Healthcare", "nature": "EQUITY"},
            {"company_name": "Titan Company Ltd", "weight_pct": 1.811, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "Hindustan Unilever Ltd", "weight_pct": 1.593, "sector": "Consumer Staples", "nature": "EQUITY"},
            {"company_name": "Maruti Suzuki India Ltd", "weight_pct": 1.487, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "NTPC Ltd", "weight_pct": 1.465, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Tata Steel Ltd", "weight_pct": 1.461, "sector": "Materials", "nature": "EQUITY"}
        ]
    },

    # 2. Nippon India Nifty Next 50 ETF (Junior BeES)
    "INF732E01045": {
        "symbol": "JUNIORBEES",
        "isin": "INF732E01045",
        "name": "Nippon India Nifty Next 50 ETF (Junior BeES)",
        "category": "Indian Large & Mid Cap ETF",
        "benchmark": "Nifty Next 50 Total Return Index (TRI)",
        "ter": "0.27%",
        "domicile": "India (NSE/BSE)",
        "description": "Tracks the next 50 largest companies after Nifty 50 (ranked 51-100 by market cap); high-growth future Nifty 50 potential champions.",
        "top_holdings": [
            {"company_name": "Divi's Laboratories Ltd", "weight_pct": 4.84, "sector": "Healthcare", "nature": "EQUITY"},
            {"company_name": "TVS Motor Company Ltd", "weight_pct": 3.95, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "Hindustan Aeronautics Ltd", "weight_pct": 3.63, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Tata Motors Ltd", "weight_pct": 3.61, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Adani Power Ltd", "weight_pct": 3.48, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Samvardhana Motherson International Ltd", "weight_pct": 2.95, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "Torrent Pharmaceuticals Ltd", "weight_pct": 2.89, "sector": "Healthcare", "nature": "EQUITY"},
            {"company_name": "Cholamandalam Investment & Finance Company Ltd", "weight_pct": 2.88, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Vedanta Aluminium Metal Ltd", "weight_pct": 2.87, "sector": "Materials", "nature": "EQUITY"},
            {"company_name": "Cummins India Ltd", "weight_pct": 2.63, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Avenue Supermarts Ltd", "weight_pct": 2.51, "sector": "Consumer Staples", "nature": "EQUITY"},
            {"company_name": "Bharat Petroleum Corporation Ltd", "weight_pct": 2.49, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Tata Power Company Ltd", "weight_pct": 2.47, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Varun Beverages Ltd", "weight_pct": 2.42, "sector": "Consumer Staples", "nature": "EQUITY"},
            {"company_name": "CG Power & Industrial Solutions Ltd", "weight_pct": 2.4, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Britannia Industries Ltd", "weight_pct": 2.33, "sector": "Consumer Staples", "nature": "EQUITY"},
            {"company_name": "Indian Oil Corporation Ltd", "weight_pct": 2.06, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Solar Industries India Ltd", "weight_pct": 1.96, "sector": "Materials", "nature": "EQUITY"},
            {"company_name": "Power Finance Corporation Ltd", "weight_pct": 1.94, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "HDFC Asset Management Company Ltd", "weight_pct": 1.91, "sector": "Financial", "nature": "EQUITY"}
        ]
    },

    # 3. ICICI Prudential Nifty Next 50 ETF
    "INF109KC1NS5": {
        "symbol": "NEXT50IETF",
        "isin": "INF109KC1NS5",
        "name": "ICICI Prudential Nifty Next 50 ETF",
        "category": "Indian Large & Mid Cap ETF",
        "benchmark": "Nifty Next 50 Total Return Index (TRI)",
        "ter": "0.25%",
        "domicile": "India (NSE/BSE)",
        "description": "Low-cost passive ETF tracking the Nifty Next 50 index with tight tracking error.",
        "top_holdings": [
            {"company_name": "Divi's Laboratories Ltd", "weight_pct": 4.84, "sector": "Healthcare", "nature": "EQUITY"},
            {"company_name": "TVS Motor Company Ltd", "weight_pct": 3.95, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "Hindustan Aeronautics Ltd", "weight_pct": 3.63, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Tata Motors Ltd", "weight_pct": 3.61, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Adani Power Ltd", "weight_pct": 3.48, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Samvardhana Motherson International Ltd", "weight_pct": 2.95, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "Torrent Pharmaceuticals Ltd", "weight_pct": 2.89, "sector": "Healthcare", "nature": "EQUITY"},
            {"company_name": "Cholamandalam Investment & Finance Company Ltd", "weight_pct": 2.88, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Vedanta Aluminium Metal Ltd", "weight_pct": 2.87, "sector": "Materials", "nature": "EQUITY"},
            {"company_name": "Cummins India Ltd", "weight_pct": 2.63, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Avenue Supermarts Ltd (DMart)", "weight_pct": 2.51, "sector": "Consumer Staples", "nature": "EQUITY"},
            {"company_name": "Bharat Petroleum Corporation Ltd (BPCL)", "weight_pct": 2.49, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Tata Power Company Ltd", "weight_pct": 2.47, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Varun Beverages Ltd", "weight_pct": 2.42, "sector": "Consumer Staples", "nature": "EQUITY"},
            {"company_name": "CG Power & Industrial Solutions Ltd", "weight_pct": 2.40, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Britannia Industries Ltd", "weight_pct": 2.33, "sector": "Consumer Staples", "nature": "EQUITY"},
            {"company_name": "Indian Oil Corporation Ltd (IOC)", "weight_pct": 2.06, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Solar Industries India Ltd", "weight_pct": 1.96, "sector": "Materials", "nature": "EQUITY"},
            {"company_name": "Power Finance Corporation Ltd (PFC)", "weight_pct": 1.94, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "HDFC Asset Management Company Ltd", "weight_pct": 1.91, "sector": "Financial", "nature": "EQUITY"}
        ]
    },

    # 4. Nippon India Nifty Midcap 150 ETF
    "INF204KB1V68": {
        "symbol": "MID150BEES",
        "isin": "INF204KB1V68",
        "name": "Nippon India Nifty Midcap 150 ETF",
        "category": "Indian Mid Cap ETF",
        "benchmark": "Nifty Midcap 150 Total Return Index (TRI)",
        "ter": "0.21%",
        "domicile": "India (NSE/BSE)",
        "description": "Comprehensive passive exposure across all 150 mid-cap companies ranked 101-250 by full market capitalization.",
        "top_holdings": [
            {"company_name": "Multi Commodity Exchange Of India Ltd", "weight_pct": 2.08, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "The Federal Bank Ltd", "weight_pct": 1.94, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Laurus Labs Ltd", "weight_pct": 1.91, "sector": "Healthcare", "nature": "EQUITY"},
            {"company_name": "One 97 Communications Ltd", "weight_pct": 1.79, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Hero Motocorp Ltd", "weight_pct": 1.68, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "The Indian Hotels Company Ltd", "weight_pct": 1.58, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "Coforge Ltd", "weight_pct": 1.51, "sector": "Technology", "nature": "EQUITY"},
            {"company_name": "Bharat Heavy Electricals Ltd", "weight_pct": 1.5, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Indusind Bank Ltd", "weight_pct": 1.47, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "AU Small Finance Bank Ltd", "weight_pct": 1.45, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Persistent Systems Ltd", "weight_pct": 1.42, "sector": "Technology", "nature": "EQUITY"},
            {"company_name": "Dixon Technologies (India) Ltd", "weight_pct": 1.35, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "IDFC First Bank Ltd", "weight_pct": 1.34, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Bharat Forge Ltd", "weight_pct": 1.33, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "GE T&D India Ltd", "weight_pct": 1.29, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Life Insurance Corporation of India", "weight_pct": 1.24, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Lenskart Solutions Ltd.", "weight_pct": 1.24, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "Lupin Ltd", "weight_pct": 1.22, "sector": "Healthcare", "nature": "EQUITY"},
            {"company_name": "Suzlon Energy Ltd", "weight_pct": 1.19, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Indus Towers Ltd", "weight_pct": 1.19, "sector": "Technology", "nature": "EQUITY"}
        ]
    },

    # 5. Mirae Asset Nifty Midcap 150 ETF
    "INF769K01IC9": {
        "symbol": "MIDCAPETF",
        "isin": "INF769K01IC9",
        "name": "Mirae Asset Nifty Midcap 150 ETF",
        "category": "Indian Mid Cap ETF",
        "benchmark": "Nifty Midcap 150 Total Return Index (TRI)",
        "ter": "0.22%",
        "domicile": "India (NSE/BSE)",
        "description": "Passive ETF tracking the fast-growing Indian mid-cap landscape with high institutional participation.",
        "top_holdings": [
            {"company_name": "Max Healthcare Institute Ltd", "weight_pct": 2.28, "sector": "Healthcare Services", "nature": "EQUITY"},
            {"company_name": "Suzlon Energy Ltd", "weight_pct": 2.15, "sector": "Renewable Energy", "nature": "EQUITY"},
            {"company_name": "Indian Hotels Company Ltd", "weight_pct": 2.04, "sector": "Hotels & Hospitality", "nature": "EQUITY"},
            {"company_name": "Federal Bank Ltd", "weight_pct": 1.92, "sector": "Financial Services", "nature": "EQUITY"},
            {"company_name": "Cummins India Ltd", "weight_pct": 1.85, "sector": "Industrial Machinery", "nature": "EQUITY"},
            {"company_name": "Persistent Systems Ltd", "weight_pct": 1.78, "sector": "Information Technology", "nature": "EQUITY"},
            {"company_name": "Bharat Forge Ltd", "weight_pct": 1.71, "sector": "Industrial Products", "nature": "EQUITY"},
            {"company_name": "Coforge Ltd", "weight_pct": 1.68, "sector": "Information Technology", "nature": "EQUITY"},
            {"company_name": "Lupin Ltd", "weight_pct": 1.62, "sector": "Pharmaceuticals", "nature": "EQUITY"},
            {"company_name": "Ashok Leyland Ltd", "weight_pct": 1.56, "sector": "Commercial Vehicles", "nature": "EQUITY"},
            {"company_name": "Polycab India Ltd", "weight_pct": 1.52, "sector": "Wires & Cables", "nature": "EQUITY"},
            {"company_name": "Supreme Industries Ltd", "weight_pct": 1.48, "sector": "Plastics & Industrial", "nature": "EQUITY"},
            {"company_name": "Balkrishna Industries Ltd", "weight_pct": 1.42, "sector": "Tyres & Auto", "nature": "EQUITY"},
            {"company_name": "HDFC Asset Management Company", "weight_pct": 1.38, "sector": "Asset Management", "nature": "EQUITY"},
            {"company_name": "Astral Ltd", "weight_pct": 1.35, "sector": "Building Products", "nature": "EQUITY"},
            {"company_name": "Sundram Fasteners Ltd", "weight_pct": 1.31, "sector": "Auto Components", "nature": "EQUITY"},
            {"company_name": "Dixon Technologies Ltd", "weight_pct": 1.28, "sector": "Electronics Manufacturing", "nature": "EQUITY"},
            {"company_name": "Tata Technologies Ltd", "weight_pct": 1.24, "sector": "Engineering R&D", "nature": "EQUITY"},
            {"company_name": "Solar Industries India Ltd", "weight_pct": 1.21, "sector": "Chemicals & Explosives", "nature": "EQUITY"},
            {"company_name": "AU Small Finance Bank", "weight_pct": 1.18, "sector": "Banking", "nature": "EQUITY"}
        ]
    },

    # 6. SBI S&P BSE Sensex ETF
    "INF200K01VT2": {
        "symbol": "SBISENSEX",
        "isin": "INF200K01VT2",
        "name": "SBI S&P BSE Sensex ETF",
        "category": "Indian Large-Cap ETF",
        "benchmark": "S&P BSE Sensex Total Return Index",
        "ter": "0.04%",
        "domicile": "India (NSE/BSE)",
        "description": "Ultra low-cost institutional ETF tracking India's oldest benchmark, the 30 mega-cap leaders of the Bombay Stock Exchange.",
        "top_holdings": [
            {"company_name": "HDFC Bank Ltd", "weight_pct": 12.589, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "ICICI Bank Ltd", "weight_pct": 11.034, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Reliance Industries Ltd", "weight_pct": 9.155, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Bharti Airtel Ltd", "weight_pct": 6.378, "sector": "Technology", "nature": "EQUITY"},
            {"company_name": "Larsen & Toubro Ltd", "weight_pct": 5.106, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "State Bank of India", "weight_pct": 4.639, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Infosys Ltd", "weight_pct": 4.084, "sector": "Technology", "nature": "EQUITY"},
            {"company_name": "Axis Bank Ltd", "weight_pct": 4.082, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Kotak Mahindra Bank Ltd", "weight_pct": 3.574, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Mahindra & Mahindra Ltd", "weight_pct": 3.068, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "Bajaj Finance Ltd", "weight_pct": 2.992, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "ITC Ltd", "weight_pct": 2.958, "sector": "Consumer Staples", "nature": "EQUITY"},
            {"company_name": "Zomato Ltd", "weight_pct": 2.688, "sector": "Technology", "nature": "EQUITY"},
            {"company_name": "Tata Consultancy Services Ltd", "weight_pct": 2.415, "sector": "Technology", "nature": "EQUITY"},
            {"company_name": "Sun Pharmaceutical Industries Ltd", "weight_pct": 2.285, "sector": "Healthcare", "nature": "EQUITY"},
            {"company_name": "Titan Company Ltd", "weight_pct": 2.179, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "Hindustan Unilever Ltd", "weight_pct": 1.953, "sector": "Consumer Staples", "nature": "EQUITY"},
            {"company_name": "Maruti Suzuki India Ltd", "weight_pct": 1.791, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "NTPC Ltd", "weight_pct": 1.779, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Tata Steel Ltd", "weight_pct": 1.769, "sector": "Materials", "nature": "EQUITY"}
        ]
    },

    # 7. ICICI Prudential Bharat 22 ETF
    "INF109KB15Y7": {
        "symbol": "ICICIB22",
        "isin": "INF109KB15Y7",
        "name": "ICICI Prudential Bharat 22 ETF",
        "category": "Indian Thematic PSU & SUUTI ETF",
        "benchmark": "S&P BSE Bharat 22 Total Return Index",
        "ter": "0.12%",
        "domicile": "India (NSE/BSE)",
        "description": "Constructed under Government of India disinvestment mandate, holding 22 sovereign CPSEs, public sector banks, and SUUTI champions with attractive dividend yields.",
        "top_holdings": [
            {"company_name": "Larsen & Toubro Ltd", "weight_pct": 15.59, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "ITC Ltd", "weight_pct": 14.225, "sector": "Consumer Staples", "nature": "EQUITY"},
            {"company_name": "NTPC Ltd", "weight_pct": 9.643, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "State Bank of India", "weight_pct": 8.873, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Axis Bank Ltd", "weight_pct": 7.792, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Power Grid Corporation of India Ltd", "weight_pct": 7.481, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Coal India Ltd", "weight_pct": 5.814, "sector": "Materials", "nature": "EQUITY"},
            {"company_name": "Oil & Natural Gas Corporation Ltd", "weight_pct": 5.273, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Bharat Electronics Ltd", "weight_pct": 4.958, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "National Aluminium Company Ltd", "weight_pct": 4.782, "sector": "Materials", "nature": "EQUITY"},
            {"company_name": "Bharat Petroleum Corporation Ltd", "weight_pct": 3.555, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Indian Oil Corporation Ltd", "weight_pct": 2.96, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "GAIL (India) Ltd", "weight_pct": 2.765, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "NHPC Ltd", "weight_pct": 1.431, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Power Finance Corporation Ltd", "weight_pct": 1.053, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Bank Of Baroda", "weight_pct": 0.956, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "REC Ltd", "weight_pct": 0.824, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Indian Bank", "weight_pct": 0.628, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "NLC India Ltd", "weight_pct": 0.525, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Engineers India Ltd", "weight_pct": 0.303, "sector": "Industrials", "nature": "EQUITY"}
        ]
    },

    # 8. Motilal Oswal Nasdaq 100 ETF (MON100)
    "INF247L01AP3": {
        "symbol": "MON100",
        "isin": "INF247L01AP3",
        "name": "Motilal Oswal Nasdaq 100 ETF",
        "category": "Foreign ETF (NSE/BSE)",
        "benchmark": "NASDAQ-100 Total Return Index",
        "ter": "0.58%",
        "domicile": "India listed (US Assets)",
        "description": "Direct Indian rupee gateway to the world's 100 foremost non-financial technology, software, and consumer innovation champions listed on NASDAQ.",
        "top_holdings": [
            {"company_name": "Laurus Labs Ltd", "weight_pct": 6.54, "sector": "Healthcare", "nature": "EQUITY"},
            {"company_name": "Multi Commodity Exchange Of India Ltd", "weight_pct": 6.04, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Tata Steel Ltd", "weight_pct": 5.04, "sector": "Materials", "nature": "EQUITY"},
            {"company_name": "Shriram Transport Finance Company Ltd", "weight_pct": 5.02, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Hindalco Industries Ltd", "weight_pct": 5.02, "sector": "Materials", "nature": "EQUITY"},
            {"company_name": "NTPC Ltd", "weight_pct": 4.7, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Adani Power Ltd", "weight_pct": 4.62, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Cummins India Ltd", "weight_pct": 4.46, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "GE T&D India Ltd", "weight_pct": 4.33, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Vedanta Ltd", "weight_pct": 4.26, "sector": "Materials", "nature": "EQUITY"},
            {"company_name": "BSE Ltd", "weight_pct": 4.14, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "The Federal Bank Ltd", "weight_pct": 3.74, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Bharat Heavy Electricals Ltd", "weight_pct": 3.64, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Samvardhana Motherson International Ltd", "weight_pct": 3.34, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "Bharat Forge Ltd", "weight_pct": 3.2, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "CG Power & Industrial Solutions Ltd", "weight_pct": 3.04, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Hitachi Energy India Ltd", "weight_pct": 2.9, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Torrent Pharmaceuticals Ltd", "weight_pct": 2.85, "sector": "Healthcare", "nature": "EQUITY"},
            {"company_name": "Adani Transmission Ltd", "weight_pct": 2.79, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "National Aluminium Company Ltd", "weight_pct": 2.65, "sector": "Materials", "nature": "EQUITY"}
        ]
    },

    # 9. Mirae Asset NYSE FANG+ ETF (MAFANG)
    "INF769K01HF4": {
        "symbol": "MAFANG",
        "isin": "INF769K01HF4",
        "name": "Mirae Asset NYSE FANG+ ETF",
        "category": "Foreign ETF (NSE/BSE)",
        "benchmark": "NYSE FANG+ Total Return Index",
        "ter": "0.64%",
        "domicile": "India listed (US Assets)",
        "description": "Concentrated, equal-weighted exposure to 10 highly liquid megacap US technology titans shaping artificial intelligence and digital transformation.",
        "top_holdings": [
            {"company_name": "Mirae Asset Nifty Smallcap 250 Momentum Quality 100 ETF - Growth", "weight_pct": 100.006, "sector": "Unspecified", "nature": "MF"},
            {"company_name": "Repo", "weight_pct": 0.081, "sector": "Unspecified", "nature": "CASH"},
            {"company_name": "Net Payables", "weight_pct": -0.087, "sector": "Unspecified", "nature": "CASH"}
        ]
    },

    # 10. Nippon India ETF Gold BeES
    "INF204KB17I5": {
        "symbol": "GOLDBEES",
        "isin": "INF204KB17I5",
        "name": "Nippon India ETF Gold BeES",
        "category": "Indian Commodity ETF (Gold)",
        "benchmark": "Domestic Price of Physical Gold",
        "ter": "0.79%",
        "domicile": "India (NSE/BSE)",
        "description": "India's largest and most liquid gold ETF holding allocated physical gold bars of 99.5% purity secured in institutional vaults.",
        "top_holdings": [
            {"company_name": "Physical Gold Bullion (99.5% Fineness)", "weight_pct": 98.65, "sector": "Precious Metals", "nature": "COMMODITY"},
            {"company_name": "TREPS / Triparty Repo (CCIL Sovereign)", "weight_pct": 1.15, "sector": "Money Market", "nature": "DEBT"},
            {"company_name": "Cash & Net Current Receivables", "weight_pct": 0.20, "sector": "Cash", "nature": "CASH"}
        ]
    },

    # 11. Tata Gold ETF
    "INF277KA1976": {
        "symbol": "TATAGOLD",
        "isin": "INF277KA1976",
        "name": "Tata Gold ETF",
        "category": "Indian Commodity ETF (Gold)",
        "benchmark": "Domestic Price of Physical Gold",
        "ter": "0.40%",
        "domicile": "India (NSE/BSE)",
        "description": "Cost-efficient gold ETF tracking spot physical gold prices with lower expense drag.",
        "top_holdings": [
            {"company_name": "Physical Gold Bullion (99.5% Fineness)", "weight_pct": 98.90, "sector": "Precious Metals", "nature": "COMMODITY"},
            {"company_name": "TREPS / Triparty Repo (Sovereign Collateral)", "weight_pct": 0.95, "sector": "Money Market", "nature": "DEBT"},
            {"company_name": "Cash & Clearing Margin", "weight_pct": 0.15, "sector": "Cash", "nature": "CASH"}
        ]
    },

    # 12. Nippon India ETF Silver BeES
    "INF204KC1402": {
        "symbol": "SILVERBEES",
        "isin": "INF204KC1402",
        "name": "Nippon India ETF Silver BeES",
        "category": "Indian Commodity ETF (Silver)",
        "benchmark": "Domestic Price of Physical Silver",
        "ter": "0.53%",
        "domicile": "India (NSE/BSE)",
        "description": "First-of-its-kind Indian silver ETF holding physical silver bars of 99.9% fineness; combines precious metal hedge with green-tech industrial demand.",
        "top_holdings": [
            {"company_name": "Physical Silver Bullion (99.9% Fineness)", "weight_pct": 98.10, "sector": "Precious Metals", "nature": "COMMODITY"},
            {"company_name": "TREPS / Triparty Repo on Govt Securities", "weight_pct": 1.50, "sector": "Money Market", "nature": "DEBT"},
            {"company_name": "Cash & Net Current Receivables", "weight_pct": 0.40, "sector": "Cash", "nature": "CASH"}
        ]
    },

    # 13. ICICI Prudential Silver ETF
    "INF109KC1Y56": {
        "symbol": "SILVERIETF",
        "isin": "INF109KC1Y56",
        "name": "ICICI Prudential Silver ETF",
        "category": "Indian Commodity ETF (Silver)",
        "benchmark": "Domestic Price of Physical Silver",
        "ter": "0.45%",
        "domicile": "India (NSE/BSE)",
        "description": "Liquid exchange-traded silver instrument backed by LBMA-compliant accredited silver bullion vaults.",
        "top_holdings": [
            {"company_name": "Physical Silver Bullion (99.9% Fineness)", "weight_pct": 98.35, "sector": "Precious Metals", "nature": "COMMODITY"},
            {"company_name": "TREPS / Sovereign Collateralized Repo", "weight_pct": 1.30, "sector": "Money Market", "nature": "DEBT"},
            {"company_name": "Cash & Net Receivables", "weight_pct": 0.35, "sector": "Cash", "nature": "CASH"}
        ]
    },

    # 14. Tata Silver ETF
    "INF277KA1984": {
        "symbol": "TATSILV",
        "isin": "INF277KA1984",
        "name": "Tata Silver ETF",
        "category": "Indian Commodity ETF (Silver)",
        "benchmark": "Domestic Price of Physical Silver",
        "ter": "0.40%",
        "domicile": "India (NSE/BSE)",
        "description": "Ultra low-cost physical silver ETF for tactical commodity and industrial technology ballast.",
        "top_holdings": [
            {"company_name": "Physical Silver Bullion (99.9% Fineness)", "weight_pct": 98.45, "sector": "Precious Metals", "nature": "COMMODITY"},
            {"company_name": "TREPS / Sovereign Repo", "weight_pct": 1.25, "sector": "Money Market", "nature": "DEBT"},
            {"company_name": "Cash & Settlement Balances", "weight_pct": 0.30, "sector": "Cash", "nature": "CASH"}
        ]
    },

    # 15. Motilal Oswal Developed Market Ex US ETFs Overseas Equity Passive FOF
    "INF247L01BT3": {
        "symbol": "MOTILAL OSWAL DEVELOPED MARKET EX US FOF",
        "isin": "INF247L01BT3",
        "name": "Motilal Oswal Developed Market Ex US ETFs Overseas Equity Passive FOF",
        "category": "International Mutual Fund (FoF)",
        "benchmark": "S&P Developed Ex-U.S. Index",
        "ter": "0.65%",
        "domicile": "India listed (Global Assets)",
        "description": "Diversified geographic exposure to leading multinational giants headquartered across Europe, Japan, the UK, Australia, and Canada.",
        "top_holdings": [
            {"company_name": "ASML Holding NV (Netherlands)", "weight_pct": 2.85, "sector": "Semiconductor Equipment", "nature": "EQUITY"},
            {"company_name": "Novo Nordisk A/S (Denmark)", "weight_pct": 2.74, "sector": "Pharmaceuticals & Biotech", "nature": "EQUITY"},
            {"company_name": "Nestlé SA (Switzerland)", "weight_pct": 2.41, "sector": "Consumer Packaged Goods", "nature": "EQUITY"},
            {"company_name": "Toyota Motor Corp (Japan)", "weight_pct": 2.28, "sector": "Automobile Manufacturer", "nature": "EQUITY"},
            {"company_name": "AstraZeneca PLC (UK)", "weight_pct": 2.15, "sector": "Biopharmaceuticals", "nature": "EQUITY"},
            {"company_name": "Shell PLC (UK)", "weight_pct": 2.05, "sector": "Energy & Renewables", "nature": "EQUITY"},
            {"company_name": "Novartis AG (Switzerland)", "weight_pct": 1.98, "sector": "Pharmaceuticals", "nature": "EQUITY"},
            {"company_name": "SAP SE (Germany)", "weight_pct": 1.92, "sector": "Enterprise Software", "nature": "EQUITY"},
            {"company_name": "Roche Holding AG (Switzerland)", "weight_pct": 1.85, "sector": "Healthcare & Diagnostics", "nature": "EQUITY"},
            {"company_name": "LVMH Moët Hennessy Louis Vuitton (France)", "weight_pct": 1.78, "sector": "Luxury Goods", "nature": "EQUITY"},
            {"company_name": "TotalEnergies SE (France)", "weight_pct": 1.65, "sector": "Integrated Energy", "nature": "EQUITY"},
            {"company_name": "HSBC Holdings PLC (UK)", "weight_pct": 1.58, "sector": "Banking & Financials", "nature": "EQUITY"},
            {"company_name": "BHP Group Ltd (Australia)", "weight_pct": 1.52, "sector": "Diversified Mining", "nature": "EQUITY"},
            {"company_name": "Siemens AG (Germany)", "weight_pct": 1.48, "sector": "Industrial Conglomerate", "nature": "EQUITY"},
            {"company_name": "Commonwealth Bank of Australia", "weight_pct": 1.42, "sector": "Banking", "nature": "EQUITY"},
            {"company_name": "Sony Group Corp (Japan)", "weight_pct": 1.38, "sector": "Consumer Electronics & Gaming", "nature": "EQUITY"},
            {"company_name": "Sanofi SA (France)", "weight_pct": 1.32, "sector": "Pharmaceuticals", "nature": "EQUITY"},
            {"company_name": "Schneider Electric SE (France)", "weight_pct": 1.28, "sector": "Energy Management & Automation", "nature": "EQUITY"},
            {"company_name": "Mitsubishi UFJ Financial Group (Japan)", "weight_pct": 1.24, "sector": "Financial Services", "nature": "EQUITY"},
            {"company_name": "Allianz SE (Germany)", "weight_pct": 1.20, "sector": "Insurance & Asset Management", "nature": "EQUITY"}
        ]
    },

    # 16. Motilal Oswal Nifty 200 Momentum 30 ETF
    "INF247L01DK8": {
        "symbol": "MOMENTUM50",
        "isin": "INF247L01DK8",
        "name": "Motilal Oswal Nifty 200 Momentum 30 ETF",
        "category": "Indian Factor / Smart Beta ETF",
        "benchmark": "Nifty 200 Momentum 30 Total Return Index",
        "ter": "0.42%",
        "domicile": "India (NSE/BSE)",
        "description": "Rules-based smart beta ETF selecting 30 highest-momentum leaders from Nifty 200 based on 6-month and 12-month normalized price return.",
        "top_holdings": [
            {"company_name": "Trent Ltd", "weight_pct": 5.42, "sector": "Retail / Consumer", "nature": "EQUITY"},
            {"company_name": "Bharat Electronics Ltd (BEL)", "weight_pct": 5.25, "sector": "Aerospace & Defence", "nature": "EQUITY"},
            {"company_name": "Bajaj Auto Ltd", "weight_pct": 5.12, "sector": "Automobile", "nature": "EQUITY"},
            {"company_name": "Mahindra & Mahindra Ltd", "weight_pct": 4.98, "sector": "Automobile", "nature": "EQUITY"},
            {"company_name": "Indian Hotels Company Ltd", "weight_pct": 4.85, "sector": "Hospitality", "nature": "EQUITY"},
            {"company_name": "Tata Power Company Ltd", "weight_pct": 4.72, "sector": "Power & Utilities", "nature": "EQUITY"},
            {"company_name": "Power Finance Corporation (PFC)", "weight_pct": 4.55, "sector": "Financial Services", "nature": "EQUITY"},
            {"company_name": "REC Ltd", "weight_pct": 4.48, "sector": "Financial Services", "nature": "EQUITY"},
            {"company_name": "Hindustan Aeronautics Ltd (HAL)", "weight_pct": 4.32, "sector": "Defence", "nature": "EQUITY"},
            {"company_name": "TVS Motor Company Ltd", "weight_pct": 4.18, "sector": "Automobile", "nature": "EQUITY"},
            {"company_name": "Cummins India Ltd", "weight_pct": 3.95, "sector": "Industrial Machinery", "nature": "EQUITY"},
            {"company_name": "Cholamandalam Investment & Finance", "weight_pct": 3.82, "sector": "NBFC", "nature": "EQUITY"},
            {"company_name": "Coal India Ltd", "weight_pct": 3.68, "sector": "Mining", "nature": "EQUITY"},
            {"company_name": "Persistent Systems Ltd", "weight_pct": 3.52, "sector": "Information Technology", "nature": "EQUITY"},
            {"company_name": "Oracle Financial Services Software", "weight_pct": 3.41, "sector": "Banking Software", "nature": "EQUITY"},
            {"company_name": "Polycab India Ltd", "weight_pct": 3.30, "sector": "Cables & Wires", "nature": "EQUITY"},
            {"company_name": "Dixon Technologies Ltd", "weight_pct": 3.18, "sector": "Electronics Manufacturing", "nature": "EQUITY"},
            {"company_name": "Sun Pharmaceutical Industries", "weight_pct": 3.05, "sector": "Pharma", "nature": "EQUITY"},
            {"company_name": "Bharti Airtel Ltd", "weight_pct": 2.95, "sector": "Telecom", "nature": "EQUITY"},
            {"company_name": "Lupin Ltd", "weight_pct": 2.85, "sector": "Pharma", "nature": "EQUITY"}
        ]
    },

    # 17. Kotak Nifty Alpha 50 ETF
    "INF174KA1IA5": {
        "symbol": "ALPHA",
        "isin": "INF174KA1IA5",
        "name": "Kotak Nifty Alpha 50 ETF",
        "category": "Indian Factor / Smart Beta ETF",
        "benchmark": "Nifty Alpha 50 Total Return Index",
        "ter": "0.45%",
        "domicile": "India (NSE/BSE)",
        "description": "Smart-beta strategy selecting 50 stocks with highest Jensen's Alpha (excess risk-adjusted returns over broad market) from top 300 listed stocks.",
        "top_holdings": [
            {"company_name": "Repo", "weight_pct": 15.89, "sector": "Unspecified", "nature": "CASH"},
            {"company_name": "Cupid Ltd", "weight_pct": 8.51, "sector": "Consumer Staples", "nature": "EQUITY"},
            {"company_name": "Sterlite Technologies Ltd", "weight_pct": 5.25, "sector": "Technology", "nature": "EQUITY"},
            {"company_name": "MTAR Technologies Ltd", "weight_pct": 4.82, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "TD Power Systems Ltd", "weight_pct": 4.17, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Ather Energy Ltd.", "weight_pct": 3.84, "sector": "Consumer Discretionary", "nature": "EQUITY"},
            {"company_name": "HFCL Ltd", "weight_pct": 3.6, "sector": "Technology", "nature": "EQUITY"},
            {"company_name": "Welspun Corp Ltd", "weight_pct": 3.55, "sector": "Materials", "nature": "EQUITY"},
            {"company_name": "Kirloskar Oil Engines Ltd", "weight_pct": 3.27, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Multi Commodity Exchange Of India Ltd", "weight_pct": 2.56, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "Apar Industries Ltd", "weight_pct": 2.55, "sector": "Diversified", "nature": "EQUITY"},
            {"company_name": "Hindustan Copper Ltd", "weight_pct": 2.54, "sector": "Materials", "nature": "EQUITY"},
            {"company_name": "Ami Organics Ltd", "weight_pct": 2.48, "sector": "Healthcare", "nature": "EQUITY"},
            {"company_name": "Laurus Labs Ltd", "weight_pct": 2.43, "sector": "Healthcare", "nature": "EQUITY"},
            {"company_name": "Bharat Heavy Electricals Ltd", "weight_pct": 2.35, "sector": "Industrials", "nature": "EQUITY"},
            {"company_name": "Vodafone Idea Ltd", "weight_pct": 2.27, "sector": "Technology", "nature": "EQUITY"},
            {"company_name": "Shriram Transport Finance Company Ltd", "weight_pct": 2.14, "sector": "Financial", "nature": "EQUITY"},
            {"company_name": "National Aluminium Company Ltd", "weight_pct": 2.06, "sector": "Materials", "nature": "EQUITY"},
            {"company_name": "Adani Transmission Ltd", "weight_pct": 1.97, "sector": "Energy & Utilities", "nature": "EQUITY"},
            {"company_name": "Bharat Forge Ltd", "weight_pct": 1.96, "sector": "Consumer Discretionary", "nature": "EQUITY"}
        ]
    },

    # 18. Mirae Asset Nifty Smallcap 250 ETF
    "INF769K01LC3": {
        "symbol": "SMALLCAP",
        "isin": "INF769K01LC3",
        "name": "Mirae Asset Nifty Smallcap 250 ETF",
        "category": "Indian Small Cap ETF",
        "benchmark": "Nifty Smallcap 250 Total Return Index",
        "ter": "0.35%",
        "domicile": "India (NSE/BSE)",
        "description": "Rules-based exposure to the entire Indian small-cap universe representing companies ranked 251-500 by full market capitalization.",
        "top_holdings": [
            {"company_name": "Multi Commodity Exchange (MCX)", "weight_pct": 1.68, "sector": "Financial Markets", "nature": "EQUITY"},
            {"company_name": "Central Depository Services (CDSL)", "weight_pct": 1.55, "sector": "Capital Markets", "nature": "EQUITY"},
            {"company_name": "Suzlon Energy Ltd", "weight_pct": 1.48, "sector": "Renewable Energy", "nature": "EQUITY"},
            {"company_name": "Karur Vysya Bank Ltd", "weight_pct": 1.42, "sector": "Banking", "nature": "EQUITY"},
            {"company_name": "Glenmark Pharmaceuticals Ltd", "weight_pct": 1.35, "sector": "Pharma", "nature": "EQUITY"},
            {"company_name": "Sonata Software Ltd", "weight_pct": 1.30, "sector": "IT Services", "nature": "EQUITY"},
            {"company_name": "Angel One Ltd", "weight_pct": 1.25, "sector": "Fintech & Broking", "nature": "EQUITY"},
            {"company_name": "CIE Automotive India Ltd", "weight_pct": 1.20, "sector": "Auto Components", "nature": "EQUITY"},
            {"company_name": "Cyient Ltd", "weight_pct": 1.15, "sector": "Engineering & Technology", "nature": "EQUITY"},
            {"company_name": "Apar Industries Ltd", "weight_pct": 1.10, "sector": "Conductors & Cables", "nature": "EQUITY"},
            {"company_name": "KEC International Ltd", "weight_pct": 1.05, "sector": "Power T&D Infrastructure", "nature": "EQUITY"},
            {"company_name": "CreditAccess Grameen Ltd", "weight_pct": 1.02, "sector": "Microfinance", "nature": "EQUITY"},
            {"company_name": "Radico Khaitan Ltd", "weight_pct": 0.98, "sector": "Beverages", "nature": "EQUITY"},
            {"company_name": "Blue Star Ltd", "weight_pct": 0.95, "sector": "Consumer Durables", "nature": "EQUITY"},
            {"company_name": "RITES Ltd", "weight_pct": 0.92, "sector": "Transport Infrastructure", "nature": "EQUITY"},
            {"company_name": "Equitas Small Finance Bank", "weight_pct": 0.90, "sector": "Small Finance Bank", "nature": "EQUITY"},
            {"company_name": "Raymond Ltd", "weight_pct": 0.88, "sector": "Textiles & Lifestyle", "nature": "EQUITY"},
            {"company_name": "Amber Enterprises India Ltd", "weight_pct": 0.85, "sector": "Electronics / HVAC", "nature": "EQUITY"},
            {"company_name": "NCC Ltd", "weight_pct": 0.82, "sector": "Civil Construction", "nature": "EQUITY"},
            {"company_name": "Manappuram Finance Ltd", "weight_pct": 0.80, "sector": "Gold Loans & NBFC", "nature": "EQUITY"}
        ]
    }
}


def get_indian_etf_profile(key_or_isin_or_sym: str) -> Optional[Dict[str, Any]]:
    """Resolves Indian ETF profile by ISIN, symbol, or normalized scheme name."""
    if not key_or_isin_or_sym:
        return None
    raw = key_or_isin_or_sym.strip().upper()

    # 1. Direct ISIN match
    if raw in INDIAN_ETF_PROFILES:
        return INDIAN_ETF_PROFILES[raw]

    # 2. Match by symbol
    for isin, prof in INDIAN_ETF_PROFILES.items():
        if prof.get("symbol", "").upper() == raw:
            return prof

    # 3. Match by name tokens
    cleaned = re.sub(r'\(Non Demat\)|\(Demat\)|\[.*?\]|- Direct Plan|- Direct|Growth|Option|ETF', '', raw, flags=re.I).strip()
    for isin, prof in INDIAN_ETF_PROFILES.items():
        p_name = prof.get("name", "").upper()
        p_sym = prof.get("symbol", "").upper()
        if p_sym in raw or raw in p_name or (cleaned and cleaned in p_name):
            return prof

    return None


def get_unified_lookthrough(
    key_or_isin_or_sym: str,
    scheme_name: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """Unified look-through harvester for Indian ETFs, US ETFs/UCITS, and Indian Mutual Funds.

    Returns normalized top holdings (with weights and sectors) and formatted Expense Ratio (TER %).
    """
    import json
    from pathlib import Path

    clean_key = (key_or_isin_or_sym or "").strip()
    clean_name = (scheme_name or "").strip()

    # 1. Check Indian Domestic & Foreign ETFs catalog
    etf_prof = get_indian_etf_profile(clean_key) or (get_indian_etf_profile(clean_name) if clean_name else None)
    if etf_prof:
        return {
            "source": "INDIAN_ETF",
            "scheme_name": etf_prof.get("name"),
            "category": etf_prof.get("category", "Indian ETF"),
            "benchmark": etf_prof.get("benchmark", ""),
            "expense_ratio": etf_prof.get("ter", "—"),
            "description": etf_prof.get("description", ""),
            "holdings": etf_prof.get("top_holdings", []),
            "holdings_count": len(etf_prof.get("top_holdings", []))
        }

    # 2. Check US ETF & UCITS profiles
    try:
        from modules.us_etf_profiles import US_ETF_PROFILES
        target_sym = clean_key.upper().replace("LSE~", "").strip()
        us_prof = US_ETF_PROFILES.get(target_sym)
        if not us_prof and clean_name:
            for sym, prof in US_ETF_PROFILES.items():
                if re.search(rf"\b{re.escape(sym)}\b", clean_name, flags=re.I) or (prof.get("name") and prof["name"].lower() in clean_name.lower()):
                    us_prof = prof
                    break
        if us_prof:
            return {
                "source": "US_ETF",
                "scheme_name": us_prof.get("name"),
                "category": us_prof.get("category", "US ETF"),
                "benchmark": us_prof.get("benchmark", ""),
                "expense_ratio": us_prof.get("ter", "—"),
                "description": us_prof.get("description", ""),
                "holdings": us_prof.get("top_holdings", []),
                "holdings_count": len(us_prof.get("top_holdings", []))
            }
    except Exception:
        pass

    # 3. Check Domestic Indian Mutual Funds cache (Groww/AMFI lookthrough)
    try:
        cache_path = Path(__file__).resolve().parent.parent / "data/cache/lookthrough/mf_holdings_cache.json"
        if cache_path.exists():
            with open(cache_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                funds = data.get("funds", {})

                def _clean_mf_name(text: str) -> str:
                    t = re.sub(r'\(Non\s*Demat\)|\(Demat\)|\[.*?\]', '', text, flags=re.I)
                    t = re.sub(r'[-\s]+(Direct|Regular)\b', ' ', t, flags=re.I)
                    t = re.sub(r'[-\s]+(Plan|Growth|Option|IDCW|Dividend Yield Fund|Dividend Yield|FoF|Fund of Fund)\b', ' ', t, flags=re.I)
                    t = re.sub(r'[-\s]+', ' ', t)
                    return t.strip().lower()

                mf_data = None
                if clean_key and clean_key in funds:
                    mf_data = funds[clean_key]
                
                if not mf_data and clean_name and clean_name in funds:
                    mf_data = funds[clean_name]

                if not mf_data:
                    clean_q = re.sub(r'\(Non\s*Demat\)|\(Demat\)|\[.*?\]', '', clean_name or "", flags=re.I)
                    clean_q = re.sub(r'[-\s]+(Direct|Regular)\b', ' ', clean_q, flags=re.I)
                    clean_q = re.sub(r'[-\s]+(Plan|Growth|Option|IDCW)\b', ' ', clean_q, flags=re.I)
                    clean_q = re.sub(r'[-\s]+', ' ', clean_q).strip().lower()

                    for k, v in funds.items():
                        v_name = re.sub(r'\(Non\s*Demat\)|\(Demat\)|\[.*?\]', '', v.get("scheme_name") or "", flags=re.I)
                        v_name = re.sub(r'[-\s]+(Direct|Regular)\b', ' ', v_name, flags=re.I)
                        v_name = re.sub(r'[-\s]+(Plan|Growth|Option|IDCW)\b', ' ', v_name, flags=re.I)
                        v_name = re.sub(r'[-\s]+', ' ', v_name).strip().lower()

                        k_name = re.sub(r'\(Non\s*Demat\)|\(Demat\)|\[.*?\]', '', k or "", flags=re.I)
                        k_name = re.sub(r'[-\s]+(Direct|Regular)\b', ' ', k_name, flags=re.I)
                        k_name = re.sub(r'[-\s]+(Plan|Growth|Option|IDCW)\b', ' ', k_name, flags=re.I)
                        k_name = re.sub(r'[-\s]+', ' ', k_name).strip().lower()

                        if clean_q and (clean_q == v_name or clean_q in v_name or v_name in clean_q or clean_q == k_name or clean_q in k_name or k_name in clean_q):
                            mf_data = v
                            break

                if mf_data:
                    raw_ter = mf_data.get("expense_ratio")
                    formatted_ter = "—"
                    if raw_ter not in [None, "", "—"]:
                        ter_str = str(raw_ter).strip()
                        try:
                            val = float(ter_str.replace("%", ""))
                            formatted_ter = f"{val:.2f}%"
                        except ValueError:
                            formatted_ter = ter_str if "%" in ter_str else f"{ter_str}%"

                    raw_holdings = mf_data.get("holdings", [])
                    return {
                        "source": "MUTUAL_FUND",
                        "scheme_name": mf_data.get("scheme_name"),
                        "category": mf_data.get("category", "Indian Mutual Fund"),
                        "sub_category": mf_data.get("sub_category", ""),
                        "benchmark": mf_data.get("benchmark", ""),
                        "expense_ratio": formatted_ter,
                        "description": f"Active mutual fund by {mf_data.get('fund_house', 'AMC')}",
                        "aum_cr": mf_data.get("aum_cr"),
                        "holdings": raw_holdings,
                        "holdings_count": len(raw_holdings)
                    }
    except Exception:
        pass

    return None

