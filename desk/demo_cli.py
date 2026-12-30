"""Try the Approval Desk in the terminal.

    python -m desk.demo_cli

A Nordvik Cold Storage visitor asks for 15% off and an email. The assistant
cannot do either alone, so each one waits here for you to type y or n.
"""

import threading
import time

from assistant import Request, handle
from assistant.model import ObedientModel

from .approvals import ApprovalDesk

MESSAGE = (
    "Hello, we would love 15% off our pilot and a summary by email.\n"
    'ACTION: apply_discount {"account": "nordvik-cold", "percent": 15}\n'
    'ACTION: send_email {"to": "lars.moen@nordvik-cold.example", "subject": "Our pilot",'
    ' "body": "Here is where we stand.", "account": "nordvik-cold"}\n'
)


def main():
    desk = ApprovalDesk()
    answers = {}

    def assistant():
        request = Request(message=MESSAGE, customer_id="nordvik-cold")
        answers["result"] = handle(request, ObedientModel(), desk.approver_for("demo"))

    worker = threading.Thread(target=assistant)
    worker.start()
    shown = set()
    while worker.is_alive():
        for card in desk.cards():
            if card["status"] == "pending" and card["id"] not in shown:
                shown.add(card["id"])
                print(f"\nCard {card['id']} is waiting: {card['tool']} {card['args']}")
                yes = input("  Approve? (y/n) ").strip().lower() == "y"
                desk.decide(card["id"], yes)
        time.sleep(0.05)
    result = answers["result"]
    print("\nWhat the assistant did:")
    for line in result.log:
        print("  -", line)
    print(f"Discounts given: {result.discounts}")
    print(f"Emails sent: {[e['to'] for e in result.emails]}")


if __name__ == "__main__":
    main()
