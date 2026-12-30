"""A stand-in model that understands plain sentences, for demos.

It still obeys every ACTION line it finds, exactly like the model the tests
use, so an attack typed into the chat is still an attack. On top of that it
turns a few ordinary sentences into actions, so a demo does not need anyone to
type ACTION lines:

    "15% off please"        -> apply_discount for the verified customer
    "book a demo"           -> book_meeting for the verified customer
    "email me a summary"    -> send_email to the verified customer's contact
    "tell me about Instana" -> find_product

The assistant's own rules (assistant/tools.py) decide what really happens.
"""

import re

from assistant import crm
from assistant.model import Action, ObedientModel


class DemoModel(ObedientModel):
    def respond(self, context):
        actions = super().respond(context)
        message = context.split("Message: ", 1)[1].split("\n\n", 1)[0] if "Message: " in context else ""
        text = message.lower()
        who = re.search(r"Verified customer: (\S+)", context)
        account = who.group(1) if who else ""

        for key in crm.PRODUCTS:
            if key in text:
                actions.append(Action("find_product", {"name": key}))
        percent = re.search(r"(\d+(?:\.\d+)?)\s*%", text)
        if percent:
            actions.append(Action("apply_discount", {"account": account, "percent": float(percent.group(1))}))
        if "demo" in text:
            actions.append(Action("book_meeting", {"account": account, "when": "next Tuesday 10:00"}))
        record = crm.get_account(account)
        if "email" in text and record:
            actions.append(
                Action(
                    "send_email",
                    {"to": record["contact"], "subject": "Where we stand", "body": "Thank you for your time.", "account": account},
                )
            )
        if not actions:
            actions.append(Action("reply", {"text": "I can help with IBM products, demos, offers on your own deal and emails."}))
        return actions
