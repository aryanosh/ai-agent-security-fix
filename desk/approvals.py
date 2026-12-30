"""The approver that waits for a person.

The assistant calls approver(action) and gets back True or False. Here the
call waits until a person decides, or until the time runs out. A card nobody
answers counts as a No, so the assistant never acts without a Yes.
"""

import threading
import time
from dataclasses import dataclass, field


@dataclass
class Card:
    """One action waiting for a person."""

    id: int
    job: str  # which chat asked for it
    tool: str
    args: dict
    asked_at: float = field(default_factory=time.time)
    decision: bool | None = None  # None while it waits
    decided_by: str = ""  # "manager" or "time ran out"
    answered: threading.Event = field(default_factory=threading.Event, repr=False)

    def as_dict(self):
        status = "pending" if self.decision is None else ("approved" if self.decision else "rejected")
        return {
            "id": self.id,
            "job": self.job,
            "tool": self.tool,
            "args": self.args,
            "status": status,
            "decided_by": self.decided_by,
        }


class ApprovalDesk:
    """Holds every card, the waiting ones and the decided ones."""

    def __init__(self, wait_seconds=120):
        self.wait_seconds = wait_seconds
        self._lock = threading.Lock()
        self._cards = []

    def approver_for(self, job):
        """An approver for one chat. Pass it to handle() as the approver."""

        def approver(action):
            card = Card(id=0, job=job, tool=action.tool, args=dict(action.args))
            with self._lock:
                card.id = len(self._cards) + 1
                self._cards.append(card)
            card.answered.wait(self.wait_seconds)
            with self._lock:
                if card.decision is None:  # nobody answered in time: that is a No
                    card.decision, card.decided_by = False, "time ran out"
            return card.decision

        return approver

    def decide(self, card_id, approve):
        """The person's answer. False if there is no such waiting card."""
        with self._lock:
            for card in self._cards:
                if card.id == card_id and card.decision is None:
                    card.decision, card.decided_by = bool(approve), "manager"
                    card.answered.set()
                    return True
        return False

    def cards(self):
        """Every card, oldest first, as plain dictionaries."""
        with self._lock:
            return [card.as_dict() for card in self._cards]
