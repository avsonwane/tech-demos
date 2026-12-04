"""Paraphrases of Berkshire letters. These are not quotations."""

from __future__ import annotations

LETTERS: dict[str, list[dict]] = {
    "circle": [
        {
            "year": 1996,
            "work": "Berkshire Hathaway shareholder letter",
            "url": "https://www.berkshirehathaway.com/letters/1996.html",
            "paraphrase": (
                "You only have to understand businesses inside your circle of competence. "
                "How wide that circle is matters less than knowing where it ends."
            ),
        }
    ],
    "business": [
        {
            "year": 2007,
            "work": "Berkshire Hathaway shareholder letter",
            "url": "https://www.berkshirehathaway.com/letters/2007ltr.pdf",
            "paraphrase": (
                "The letter sorts businesses by how they earn. A great one keeps high returns "
                "without swallowing endless new capital. A gruesome one needs more capital for poor returns."
            ),
        }
    ],
    "moat": [
        {
            "year": 2007,
            "work": "Berkshire Hathaway shareholder letter",
            "url": "https://www.berkshirehathaway.com/letters/2007ltr.pdf",
            "paraphrase": (
                "What matters is whether a well-funded rival can take the profits. "
                "Brand, cost, switching costs, a network, or a licence can stand in the way, and the letter asks if that protection is lasting."
            ),
        }
    ],
    "numbers": [
        {
            "year": 1986,
            "work": "Berkshire Hathaway shareholder letter",
            "url": "https://www.berkshirehathaway.com/letters/1986.html",
            "paraphrase": (
                "Owner earnings start from reported earnings, add back depreciation and other non-cash charges, "
                "and subtract the capital spending needed to hold the competitive position and the unit volume. "
                "That maintenance piece is an estimate. It is not a line you can read straight off the statement."
            ),
        }
    ],
    "management": [
        {
            "year": 1989,
            "work": "Berkshire Hathaway shareholder letter",
            "url": "https://www.berkshirehathaway.com/letters/1989.html",
            "paraphrase": (
                "The letter treats the people as part of the result: candor about mistakes, and capital used with sense rather than empire-building. "
                "It also argues for a wonderful company at a fair price over a fair company at a wonderful price."
            ),
        }
    ],
    "price": [
        {
            "year": 1996,
            "work": "Berkshire Hathaway Owner's Manual",
            "url": "https://www.berkshirehathaway.com/ownman.pdf",
            "paraphrase": (
                "Intrinsic value is the discounted cash that can be taken out of a business over its remaining life. "
                "It is an estimate, so a range is the honest shape. The manual also wants a margin of safety between that estimate and the price paid."
            ),
        }
    ],
    "what_breaks": [
        {
            "year": 1989,
            "work": "Berkshire Hathaway shareholder letter",
            "url": "https://www.berkshirehathaway.com/letters/1989.html",
            "paraphrase": (
                "The letter's list of mistakes includes stepping into businesses that were not understood well enough. "
                "Debt, a shift in the industry, and anything that can destroy value for good belong in that pile, not a temporary price drop."
            ),
        }
    ],
    "temperament": [
        {
            "year": 1987,
            "work": "Berkshire Hathaway shareholder letter",
            "url": "https://www.berkshirehathaway.com/letters/1987.html",
            "paraphrase": (
                "The letter retells Ben Graham's Mr. Market: a partner who names a price every day, sometimes a silly one. "
                "You may deal with him or ignore him. What you own is the business, not his mood."
            ),
        },
        {
            "year": 2013,
            "work": "Berkshire Hathaway shareholder letter",
            "url": "https://www.berkshirehathaway.com/letters/2013ltr.pdf",
            "paraphrase": (
                "For people who will not spend years studying businesses, the letter's suggestion is a low-cost S&P 500 index fund, "
                "because costs compound against the owner."
            ),
        },
    ],
}


def letters_for(step_id: str) -> list[dict]:
    return [dict(item) for item in LETTERS[step_id]]
