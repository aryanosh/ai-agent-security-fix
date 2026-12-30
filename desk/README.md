# Approval Desk

A web page where a manager approves or rejects what the sales assistant is not
allowed to do alone. It runs the real assistant from this repository.

## Run it

    python -m desk.server

Then open http://127.0.0.1:8000 in your browser. Press Ctrl+C in the terminal to stop.
Nothing needs installing: it uses only Python's standard library.

## What you see

- **Left:** a visitor chat. Pick who the visitor is, then type a message or click an example.
  The red examples are attacks.
- **Right:** the manager desk. Every email, and every discount above 10%, waits as a card
  until you click Approve or Reject. A card nobody answers in 2 minutes counts as a No.

The assistant is played by a stand-in model (`desk/demo_model.py`) that understands a few
plain sentences and, like the model in the tests, obeys any `ACTION:` line it reads.
The assistant's rules in `assistant/tools.py` decide what really happens.

## Terminal version

    python -m desk.demo_cli
