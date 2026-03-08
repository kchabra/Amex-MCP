"""
Amex Gold Card — Static Benefits Configuration
All benefit amounts, multipliers, and rules hardcoded from published Amex data.
"""

GOLD_CARD_BENEFITS = {
    "card_name": "American Express® Gold Card",
    "annual_fee": 325,
    "annual_fee_note": "As of 2024 fee increase from $250",

    # ─── Points Multipliers ───────────────────────────────────────────────────
    "points_multipliers": {
        "dining_restaurants": {
            "multiplier": 4,
            "description": "4x MR points at restaurants worldwide",
            "includes": ["sit-down restaurants", "fast food", "cafes", "bars", "food delivery"],
            "excludes": ["grocery stores", "wholesale clubs"],
        },
        "us_supermarkets": {
            "multiplier": 4,
            "description": "4x MR points at U.S. supermarkets (up to $25,000/year, then 1x)",
            "annual_cap_usd": 25000,
            "cap_note": "After $25k spend, drops to 1x for remainder of calendar year",
        },
        "flights": {
            "multiplier": 3,
            "description": "3x MR points on flights booked directly with airlines or on amextravel.com",
            "includes": ["direct airline bookings", "amextravel.com"],
            "excludes": ["third-party OTAs like Expedia, Kayak"],
        },
        "everything_else": {
            "multiplier": 1,
            "description": "1x MR points on all other purchases",
        },
    },

    # ─── Annual Credits ───────────────────────────────────────────────────────
    "credits": {
        "dining_credit": {
            "type": "monthly",
            "amount_per_period": 10,
            "annual_value": 120,
            "reset": "monthly",
            "reset_day": 1,
            "description": "$10/month dining credit at select partners",
            "qualifying_merchants": [
                "Grubhub",
                "The Cheesecake Factory",
                "Goldbelly",
                "Wine.com",
                "Five Guys",
                "Milk Bar",
            ],
            "how_to_use": "Must be enrolled. Credit auto-applies to qualifying purchases.",
            "enrollment_required": True,
        },
        "uber_cash": {
            "type": "monthly",
            "amount_per_period": 10,
            "annual_value": 120,
            "reset": "monthly",
            "reset_day": 1,
            "description": "$10/month Uber Cash for Uber Eats or Uber rides in the US",
            "qualifying_merchants": ["Uber Eats", "Uber"],
            "how_to_use": "Add Gold card to Uber account. $10 Uber Cash added automatically each month.",
            "enrollment_required": True,
            "note": "Must use Amex Gold as payment method in Uber app",
        },
        "resy_credit": {
            "type": "semi_annual",
            "amount_per_period": 50,
            "annual_value": 100,
            "reset": "semi_annual",
            "periods": [
                {"label": "H1", "start_month": 1, "end_month": 6},
                {"label": "H2", "start_month": 7, "end_month": 12},
            ],
            "description": "$50 semi-annual Resy dining credit (Jan–Jun, Jul–Dec)",
            "qualifying_merchants": ["Resy partner restaurants"],
            "how_to_use": "Book via Resy app or website. Credit applies to eligible dining purchases.",
            "enrollment_required": True,
            "note": "Must book through Resy and pay with Amex Gold card",
        },
        "dunkin_credit": {
            "type": "monthly",
            "amount_per_period": 7,
            "annual_value": 84,
            "reset": "monthly",
            "reset_day": 1,
            "description": "$7/month Dunkin' credit",
            "qualifying_merchants": ["Dunkin'", "Dunkin Donuts"],
            "how_to_use": "Enroll card. Credit auto-applies to Dunkin' purchases.",
            "enrollment_required": True,
        },
    },

    # ─── Total Annual Credit Value ────────────────────────────────────────────
    "total_annual_credit_value": 424,  # $120 dining + $120 Uber + $100 Resy + $84 Dunkin
    "net_annual_fee_after_credits": -99,  # $325 fee - $424 credits = net positive

    # ─── Other Benefits ───────────────────────────────────────────────────────
    "other_benefits": {
        "no_foreign_transaction_fees": True,
        "purchase_protection": "Up to $10,000 per claim, $50,000 per year",
        "extended_warranty": "Up to 1 additional year on eligible warranties of 5 years or less",
        "baggage_insurance": "Up to $1,250 for carry-on, $500 for checked bags",
        "trip_delay_insurance": "Up to $300 per trip, max 2 claims per 12 months",
        "global_assist_hotline": True,
        "hotel_collection": "$100 hotel credit + room upgrade when booking 2+ nights via Amex Travel",
    },

    # ─── Welcome Offer (current as of 2024) ──────────────────────────────────
    "welcome_offer": {
        "points": 60000,
        "spend_requirement_usd": 6000,
        "spend_window_months": 6,
        "description": "Earn 60,000 MR points after spending $6,000 in first 6 months",
    },
}
