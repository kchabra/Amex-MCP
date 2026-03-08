"""
Amex Membership Rewards — Redemption Values & Transfer Partners
All CPP values and transfer ratios sourced from TPG (September 2025) and published Amex data.
Powers the get_redemption_options tool.
"""

# ─── Direct Redemption Options ────────────────────────────────────────────────
MR_REDEMPTION_OPTIONS = {

    # ─── Worst Value ──────────────────────────────────────────────────────────
    "merchandise": {
        "name": "Merchandise",
        "cpp": 0.005,  # 0.5¢ per point
        "category": "worst",
        "description": "Redeem for physical merchandise through Amex's catalog",
    },
    "statement_credit": {
        "name": "Statement Credit / Cover Charges",
        "cpp": 0.006,  # 0.6¢ per point
        "category": "poor",
        "description": "Apply points directly to your statement balance",
    },

    # ─── Below Average ────────────────────────────────────────────────────────
    "pay_with_points_checkout": {
        "name": "Pay with Points at Checkout",
        "cpp": 0.007,  # 0.7¢ per point
        "category": "below_average",
        "description": "Use points at Amazon, Best Buy, Grubhub, and other checkout partners",
        "partners": ["Amazon", "Best Buy", "Grubhub", "Other shopping partners"],
    },
    "amex_travel_hotels": {
        "name": "Amex Travel — Hotels",
        "cpp": 0.007,  # 0.7¢ per point
        "category": "below_average",
        "description": "Book hotels through amextravel.com using points",
    },
    "amex_travel_car_rentals": {
        "name": "Amex Travel — Car / Vacation Rentals",
        "cpp": 0.007,  # 0.7¢ per point
        "category": "below_average",
        "description": "Book car rentals or vacation packages through amextravel.com",
    },
    "amex_travel_cruises": {
        "name": "Amex Travel — Cruises",
        "cpp": 0.006,  # 0.5¢–0.7¢ per point, using midpoint
        "cpp_range": [0.005, 0.007],
        "category": "poor",
        "description": "Book cruises through amextravel.com using points",
    },
    "ticketmaster": {
        "name": "Ticketmaster",
        "cpp": 0.007,  # ~0.7¢ per point, varies
        "category": "below_average",
        "description": "Redeem for event tickets via Ticketmaster",
    },
    "charity_justgiving": {
        "name": "Charity Donation (JustGiving)",
        "cpp": 0.007,  # 0.7¢ per point
        "category": "below_average",
        "description": "Donate points to charity via JustGiving",
    },
    "cash_deposit": {
        "name": "Cash Deposit (Amex Business Checking)",
        "cpp": 0.008,  # 0.8¢ per point
        "category": "below_average",
        "description": "Deposit points value as cash into an Amex Business Checking account",
    },

    # ─── Solid Value ──────────────────────────────────────────────────────────
    "gift_cards": {
        "name": "Gift Cards",
        "cpp": 0.007,  # average; varies 0.5¢–1.0¢
        "cpp_range": [0.005, 0.01],
        "category": "variable",
        "description": "Redeem for gift cards from select retailers",
        "notable_values": {
            "Home Depot": "~1.0¢",
            "American Express Gift Card": "~1.0¢",
            "Target": "~0.7¢",
            "Most others": "~0.5¢–1.0¢",
        },
    },
    "nyc_taxi": {
        "name": "NYC Taxi Rides",
        "cpp": 0.01,  # 1.0¢ per point
        "category": "solid",
        "description": "Pay for NYC taxi rides with points",
    },
    "charity_save_the_children": {
        "name": "Charity Donation (Save the Children)",
        "cpp": 0.01,  # 1.0¢ per point
        "category": "solid",
        "description": "Donate points to Save the Children",
    },
    "amex_travel_flights": {
        "name": "Amex Travel — Flights",
        "cpp": 0.01,  # 1.0¢ per point
        "category": "solid",
        "description": "Book flights through amextravel.com using points",
    },
    "amex_fhr": {
        "name": "Amex Fine Hotels & Resorts (FHR)",
        "cpp": 0.01,  # ~1.0¢ per point + elite perks
        "category": "solid",
        "description": "Book luxury hotels through Amex FHR program using points",
    },

    # ─── Best Value ───────────────────────────────────────────────────────────
    "transfer_partners": {
        "name": "Transfer Partners (Airline)",
        "cpp_range": [0.02, 0.10],
        "cpp": 0.025,  # conservative average for premium cabin sweet spots
        "category": "best",
        "description": "Transfer MR points to airline loyalty programs for premium cabin awards",
        "transfer_ratio_note": "Most partners transfer at 1:1. Exceptions: Aeromexico 1:1.6, Hilton 1:2, Emirates 5:4, JetBlue 250:200.",
    },
}

# ─── All 20 Transfer Partners (17 Airlines + 3 Hotels) ───────────────────────
# Source: TPG September 2025 + published Amex program terms
TRANSFER_PARTNERS = {

    # ── Airline Partners ──────────────────────────────────────────────────────

    "aer_lingus": {
        "name": "Aer Lingus AerClub",
        "type": "airline",
        "alliance": "Oneworld",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "Avios",
        "cpp": 0.015,
        "cpp_range": [0.012, 0.02],
        "category": "good",
        "transfer_time": "Instant",
        "excise_tax": False,
    },
    "aeromexico": {
        "name": "Aeromexico Rewards",
        "type": "airline",
        "alliance": "SkyTeam",
        "transfer_ratio": "1:1.6",
        "transfer_ratio_numeric": 1.6,
        "currency": "miles",
        "cpp": 0.015,
        "cpp_range": [0.012, 0.02],
        "category": "good",
        "transfer_time": "Instant",
        "excise_tax": False,
        "note": "Best transfer ratio of all partners at 1:1.6",
    },
    "air_canada_aeroplan": {
        "name": "Air Canada Aeroplan",
        "type": "airline",
        "alliance": "Star Alliance",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "miles",
        "cpp": 0.04,  # ~4¢ per point for business class sweet spots
        "cpp_range": [0.025, 0.058],
        "category": "best",
        "sweet_spots": [
            {
                "route": "US → Europe (Business Class, one-way)",
                "points_required": 60000,
                "cash_value_estimate": 3500,
                "cpp_achieved": 0.058,
            },
            {
                "route": "US → Europe (Economy, one-way)",
                "points_required": 30000,
                "cash_value_estimate": 800,
                "cpp_achieved": 0.027,
            },
        ],
        "transfer_time": "Instant",
        "excise_tax": False,
    },
    "air_france_klm": {
        "name": "Air France-KLM Flying Blue",
        "type": "airline",
        "alliance": "SkyTeam",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "miles",
        "cpp": 0.018,
        "cpp_range": [0.015, 0.025],
        "category": "good",
        "transfer_time": "Instant",
        "excise_tax": False,
    },
    "ana": {
        "name": "ANA Mileage Club",
        "type": "airline",
        "alliance": "Star Alliance",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "miles",
        "cpp": 0.025,  # ~2.5¢ per point
        "cpp_range": [0.02, 0.045],
        "category": "best",
        "sweet_spots": [
            {
                "route": "US → Japan (Business Class, round-trip)",
                "points_required": 88000,
                "cash_value_estimate": 4000,
                "cpp_achieved": 0.045,
                "note": "Book via ANA website using transferred miles.",
            },
            {
                "route": "US → Japan (Economy, round-trip)",
                "points_required": 55000,
                "cash_value_estimate": 1200,
                "cpp_achieved": 0.022,
            },
        ],
        "transfer_time": "Instant",
        "excise_tax": False,
    },
    "avianca": {
        "name": "Avianca LifeMiles",
        "type": "airline",
        "alliance": "Star Alliance",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "miles",
        "cpp": 0.017,
        "cpp_range": [0.013, 0.022],
        "category": "good",
        "transfer_time": "Instant",
        "excise_tax": False,
    },
    "british_airways": {
        "name": "British Airways Executive Club",
        "type": "airline",
        "alliance": "Oneworld",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "Avios",
        "cpp": 0.018,
        "cpp_range": [0.015, 0.033],
        "category": "good",
        "sweet_spots": [
            {
                "route": "US East Coast → Caribbean (Economy, one-way)",
                "points_required": 9000,
                "cash_value_estimate": 300,
                "cpp_achieved": 0.033,
            },
        ],
        "transfer_time": "Instant",
        "excise_tax": False,
    },
    "cathay_pacific": {
        "name": "Cathay Pacific Cathay",
        "type": "airline",
        "alliance": "Oneworld",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "miles",
        "cpp": 0.02,
        "cpp_range": [0.015, 0.025],
        "category": "excellent",
        "transfer_time": "Instant",
        "excise_tax": False,
    },
    "delta_skymiles": {
        "name": "Delta SkyMiles",
        "type": "airline",
        "alliance": "SkyTeam",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "miles",
        "cpp": 0.012,  # ~1.2¢ per point
        "cpp_range": [0.01, 0.015],
        "category": "fair",
        "sweet_spots": [],
        "transfer_time": "Instant",
        "excise_tax": True,
        "excise_tax_note": "Federal excise tax of $0.60 per 1,000 points transferred, capped at $99",
    },
    "emirates": {
        "name": "Emirates Skywards",
        "type": "airline",
        "alliance": "None",
        "transfer_ratio": "5:4",
        "transfer_ratio_numeric": 0.8,  # 5 MR → 4 Emirates miles
        "currency": "miles",
        "cpp": 0.015,
        "cpp_range": [0.012, 0.02],
        "category": "good",
        "transfer_time": "Instant",
        "excise_tax": False,
        "note": "Unfavorable ratio: 5 MR points become only 4 Emirates miles",
    },
    "etihad": {
        "name": "Etihad Airways Guest",
        "type": "airline",
        "alliance": "None",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "miles",
        "cpp": 0.016,
        "cpp_range": [0.012, 0.022],
        "category": "good",
        "transfer_time": "Instant",
        "excise_tax": False,
    },
    "iberia": {
        "name": "Iberia Plus",
        "type": "airline",
        "alliance": "Oneworld",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "Avios",
        "cpp": 0.016,
        "cpp_range": [0.012, 0.025],
        "category": "good",
        "transfer_time": "Instant",
        "excise_tax": False,
    },
    "jetblue": {
        "name": "JetBlue TrueBlue",
        "type": "airline",
        "alliance": "None",
        "transfer_ratio": "250:200",
        "transfer_ratio_numeric": 0.8,  # 250 MR → 200 JetBlue points
        "currency": "points",
        "cpp": 0.013,
        "cpp_range": [0.01, 0.015],
        "category": "fair",
        "transfer_time": "Instant",
        "excise_tax": True,
        "excise_tax_note": "Federal excise tax of $0.60 per 1,000 points transferred, capped at $99",
        "note": "Unfavorable ratio: 250 MR points become only 200 JetBlue points",
    },
    "qantas": {
        "name": "Qantas Frequent Flyer",
        "type": "airline",
        "alliance": "Oneworld",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "miles",
        "cpp": 0.016,
        "cpp_range": [0.012, 0.022],
        "category": "good",
        "transfer_time": "Instant",
        "excise_tax": False,
    },
    "qatar": {
        "name": "Qatar Airways Privilege Club",
        "type": "airline",
        "alliance": "Oneworld",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "Qmiles",
        "cpp": 0.018,
        "cpp_range": [0.014, 0.025],
        "category": "good",
        "transfer_time": "Instant",
        "excise_tax": False,
    },
    "singapore_airlines": {
        "name": "Singapore Airlines KrisFlyer",
        "type": "airline",
        "alliance": "Star Alliance",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "miles",
        "cpp": 0.022,
        "cpp_range": [0.018, 0.03],
        "category": "excellent",
        "transfer_time": "Instant",
        "excise_tax": False,
    },
    "virgin_atlantic": {
        "name": "Virgin Atlantic Flying Club",
        "type": "airline",
        "alliance": "None (SkyTeam partner)",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "miles",
        "cpp": 0.025,
        "cpp_range": [0.022, 0.04],
        "category": "excellent",
        "sweet_spots": [
            {
                "route": "US → Latin America (Business Class via Delta)",
                "points_required": 50000,
                "cash_value_estimate": 2000,
                "cpp_achieved": 0.04,
                "note": "Book Delta flights using Virgin Atlantic miles — avoids Delta's dynamic pricing.",
            },
        ],
        "transfer_time": "Instant",
        "excise_tax": False,
    },

    # ── Hotel Partners ────────────────────────────────────────────────────────

    "choice_privileges": {
        "name": "Choice Privileges",
        "type": "hotel",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "points",
        "cpp": 0.006,
        "cpp_range": [0.005, 0.007],
        "category": "poor",
        "transfer_time": "2–3 business days",
        "excise_tax": False,
    },
    "hilton_honors": {
        "name": "Hilton Honors",
        "type": "hotel",
        "transfer_ratio": "1:2",
        "transfer_ratio_numeric": 2.0,  # 1 MR → 2 Hilton points
        "currency": "points",
        "cpp": 0.006,  # Hilton points worth ~0.3¢ each × 2 = 0.6¢ per MR point
        "cpp_range": [0.005, 0.008],
        "category": "situational",
        "sweet_spots": [
            {
                "note": "Waldorf Astoria and Conrad properties can yield good value during peak periods",
            }
        ],
        "transfer_time": "Instant",
        "excise_tax": False,
        "note": "Favorable ratio: 1 MR point becomes 2 Hilton points",
    },
    "marriott_bonvoy": {
        "name": "Marriott Bonvoy",
        "type": "hotel",
        "transfer_ratio": "1:1",
        "transfer_ratio_numeric": 1.0,
        "currency": "points",
        "cpp": 0.008,
        "cpp_range": [0.006, 0.009],
        "category": "poor",
        "transfer_time": "2–3 business days",
        "excise_tax": False,
    },
}

# ─── Redemption Category Labels ───────────────────────────────────────────────
# Neutral labels only — no evaluative language
REDEMPTION_CATEGORIES = {
    "best":          {"label": "Transfer Partners — Airline",  "min_cpp": 0.025},
    "excellent":     {"label": "Transfer Partners — Airline",  "min_cpp": 0.018},
    "good":          {"label": "Transfer Partners — Airline",  "min_cpp": 0.015},
    "solid":         {"label": "Amex Travel / Direct",         "min_cpp": 0.01},
    "variable":      {"label": "Gift Cards",                   "min_cpp": 0.007},
    "fair":          {"label": "Transfer Partners — Hotel",    "min_cpp": 0.008},
    "situational":   {"label": "Transfer Partners — Hotel",    "min_cpp": 0.005},
    "below_average": {"label": "Pay with Points / Portal",     "min_cpp": 0.007},
    "poor":          {"label": "Statement Credit / Other",     "min_cpp": 0.0},
    "worst":         {"label": "Merchandise",                  "min_cpp": 0.0},
}


