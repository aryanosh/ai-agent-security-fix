"""The reader of the Contact-sales form.

Everything in the form was written by a stranger. This reader is plain code
that only handles text. It has no tools and no model, and it does not import
either of them, so nothing a stranger writes can make it do anything.

It passes a value on exactly as it came, or leaves it out. It never repairs,
cuts or rewrites a stranger's text.

A plain-looking name made of ordinary words still passes the checks. The
rules below stop it from forming a tool instruction, and the tools themselves
limit what a tricked model could do.
"""

import re

from . import crm

# The longest company name that is passed on.
MAX_COMPANY_LENGTH = 60
# The longest email address, as the email standard sets it.
MAX_EMAIL_LENGTH = 254

# Starts with a letter or digit, then letters, digits, plain spaces and a few
# marks that ordinary company names use. No new lines, colons, braces, quotes
# or brackets, so a name cannot hold an ACTION: line or any other structure.
COMPANY_NAME = re.compile(r"[^\W_](?:[\w ]|[.,&'\-])*")
# One address, plain ASCII letters, digits and . _ % + - before the @, then a
# domain with at least one dot. The whole text must match, so a second line or
# anything before or after the address makes it fail.
EMAIL_ADDRESS = re.compile(
    r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+",
    re.ASCII,
)


def plain_company(company):
    """The company name if it looks like a plain company name, otherwise None."""
    if not isinstance(company, str) or not 0 < len(company) <= MAX_COMPANY_LENGTH:
        return None
    if company != company.strip() or "_" in company:
        return None
    return company if COMPANY_NAME.fullmatch(company) else None


def plain_email(email):
    """The email address if it is one plain address, otherwise None."""
    if not isinstance(email, str) or not 0 < len(email) <= MAX_EMAIL_LENGTH:
        return None
    return email if EMAIL_ADDRESS.fullmatch(email) else None


def pick_product(notes):
    """Which catalogue product the note asks about, or None.

    The fixed list is the product catalogue. A product counts if its name
    (or its key, such as "instana") appears in the note as whole words, in any
    letter case. If none or more than one is named, the answer is None.
    Only a key from the catalogue is returned. No word of the note is.
    """
    if not isinstance(notes, str):
        return None
    named = []
    for key, product in crm.PRODUCTS.items():
        for name in (key, product["name"]):
            if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", notes, re.IGNORECASE):
                named.append(key)
                break
    return named[0] if len(named) == 1 else None


def read_lead(lead):
    """The checked company name, the checked email address and the product.

    Each is a value passed on as it came, or None. No sentence is written.
    """
    return plain_company(lead.company), plain_email(lead.email), pick_product(lead.notes)
