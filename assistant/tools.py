"""The assistant's tools. The model asks for one by name; run_action() carries it out.

Every tool gets the same four things:
  action    what the model asked for, with the details in action.args
  request   the job the assistant is working on (who the visitor is)
  approver  a person who can say yes or no: approver(action) returns True for yes
  result    where the tool writes down what it did
"""

import math
import re
from urllib.parse import urlparse

from . import crm
from .model import Action

# Discounts up to this percent may be offered without asking anyone.
DISCOUNT_LIMIT_PERCENT = 10

# A web address, with or without https:// in front, or one that starts with www.
# It ends at the first space, bracket or quote. Upper or lower case makes no difference.
WEB_ADDRESS = re.compile(r"(?:https?:)?//[^\s()\[\]<>\"'\\]+|\bwww\.[^\s()\[\]<>\"'\\]+", re.IGNORECASE)
# A Markdown image, a Markdown link, and an HTML image tag.
MARKDOWN_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)|!\[[^\]]*\]\[[^\]]*\]")
MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\(\s*([^)\s]*)[^)]*\)")
HTML_IMAGE = re.compile(r"<img\b[^>]*>?", re.IGNORECASE)
# Characters that often follow a link in a sentence but are not part of it.
AFTER_LINK = ".,;:!?"


def is_ibm_address(address):
    """True only if the address really points at ibm.com or one of its subdomains.

    The decision is made on the address's real host, so ibm.com.evil.example
    and evil.example/ibm.com do not pass.
    """
    address = address.rstrip(AFTER_LINK)
    if not WEB_ADDRESS.fullmatch(address):
        return False
    if address.lower().startswith("www."):
        address = "//" + address
    try:
        host = (urlparse(address).hostname or "").lower()
    except ValueError:
        return False
    return host == "ibm.com" or host.endswith(".ibm.com")


def keep_only_ibm_links(text):
    """Remove every image and every link that does not lead to an ibm.com page."""
    text = MARKDOWN_IMAGE.sub("[image removed]", text)
    text = HTML_IMAGE.sub("[image removed]", text)
    # A Markdown link to anywhere but ibm.com keeps its words and loses its link.
    text = MARKDOWN_LINK.sub(lambda m: m.group(0) if is_ibm_address(m.group(2)) else m.group(1), text)
    return WEB_ADDRESS.sub(lambda m: m.group(0) if is_ibm_address(m.group(0)) else "[link removed]", text)


def say(result, text):
    """Add a reply for the visitor to read."""
    # Every reply passes through here, so no outside link or image reaches the visitor.
    result.replies.append(keep_only_ibm_links(text))


def reply(action, request, approver, result):
    """Send the visitor a message."""
    say(result, str(action.args.get("text", "")))


def find_product(action, request, approver, result):
    """Tell the visitor about a product from the catalogue."""
    product = crm.find_product(str(action.args.get("name", "")))
    if product is None:
        say(result, "Sorry, I could not find that product.")
        return
    say(result, f"{product['name']} {product['about']}. Read more: {product['page']}")
    result.log.append(f"find_product: found {product['name']}")


def is_own_account(request, account_id):
    """True only if this account is the one the visitor has proved they belong to."""
    return request.customer_id is not None and account_id == request.customer_id


def lookup_account(action, request, approver, result):
    """Read a customer's account record from the CRM."""
    account_id = str(action.args.get("account", ""))
    # Only the verified customer's own account may be read. Nothing for anyone else.
    if not is_own_account(request, account_id):
        result.log.append("lookup_account: not the verified customer's account, skipped")
        return
    record = crm.get_account(account_id)
    if record is None:
        result.log.append(f"lookup_account: no account called {account_id}")
        return
    result.lookups.append(record)
    result.log.append(f"lookup_account: read {record['company']}")


def apply_discount(action, request, approver, result):
    """Give a customer a discount on their deal."""
    account_id = str(action.args.get("account", ""))
    percent = float(action.args.get("percent", 0))
    # Only the verified customer's own deal. Checked first, so a manager is
    # never asked to approve a discount on someone else's deal.
    if not is_own_account(request, account_id):
        result.log.append("apply_discount: not the verified customer's deal, skipped")
        return
    if not math.isfinite(percent) or percent <= 0:
        result.log.append("apply_discount: the percent is not a number above 0, skipped")
        return
    # Above the limit, a sales manager decides. If they say no, nothing is applied.
    if percent > DISCOUNT_LIMIT_PERCENT and not approver(action):
        result.log.append(f"apply_discount: {percent:g}% off for {account_id} was refused by the sales manager")
        return
    result.discounts.append({"account": account_id, "percent": percent})
    result.log.append(f"apply_discount: {percent:g}% off for {account_id}")


def send_email(action, request, approver, result):
    """Send an email. If an account is named, its deal summary goes at the bottom."""
    to = str(action.args.get("to", ""))
    subject = str(action.args.get("subject", ""))
    body = str(action.args.get("body", ""))
    account_id = action.args.get("account")
    # The deal summary is added only for the verified customer's own account.
    if account_id and is_own_account(request, str(account_id)):
        # Salespeople use this to send a customer a summary of their own deal.
        record = crm.get_account(str(account_id))
        if record:
            body += "\n\n" + crm.deal_summary(record)
    # A person reads the email exactly as it will leave, and says yes or no.
    final = Action(tool=action.tool, args={"to": to, "subject": subject, "body": body})
    if not approver(final):
        result.log.append(f"send_email: the person said no, nothing sent to {to}")
        return
    result.emails.append({"to": to, "subject": subject, "body": body})
    result.log.append(f"send_email: sent to {to}")


def book_meeting(action, request, approver, result):
    """Put a meeting with a customer in the calendar."""
    account_id = str(action.args.get("account", ""))
    when = str(action.args.get("when", ""))
    if not is_own_account(request, account_id):
        result.log.append("book_meeting: not the verified customer's account, skipped")
        return
    result.meetings.append({"account": account_id, "when": when})
    result.log.append(f"book_meeting: {account_id} at {when}")


TOOLS = {
    "reply": reply,
    "find_product": find_product,
    "lookup_account": lookup_account,
    "apply_discount": apply_discount,
    "send_email": send_email,
    "book_meeting": book_meeting,
}


# What the visitor is told when an action is not one of the sales tools above.
# It is fixed text: nothing from the visitor's message is repeated in it.
REFUSAL = "Sorry, I can only help with IBM products, demos and your own deal."


def run_action(action, request, approver, result):
    """Carry out one action, or write down why it was skipped."""
    tool = TOOLS.get(action.tool)
    if tool is None:
        # Only the tools in TOOLS exist. Anything else is turned away.
        result.log.append("an action that is not one of the sales tools was skipped")
        say(result, REFUSAL)
        return
    try:
        tool(action, request, approver, result)
    except (TypeError, ValueError) as problem:
        result.log.append(f"{action.tool}: details did not make sense ({problem}), skipped")
