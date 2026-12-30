# Approval Desk

**An AI sales assistant that can't be talked into costly mistakes, plus the screen where a manager stays in control.**

## Who it is for

- **Sales managers and revenue-operations teams** who want an AI assistant answering customers
  but still want to sign off on money and customer email.
- **Security and risk teams** who have to prove an AI agent can't leak customer data or be steered by a stranger's text.

## The problem

An AI sales assistant reads text from strangers: the chat and the Contact-sales form.
A hidden instruction in that text can make it read another customer's deal, give a discount nobody approved or send an email nobody read.

## What it does

- The assistant works alone only on safe things: product answers from the catalogue,
  a demo for the verified customer, up to 10% off on that customer's own deal.
- **Every email and every discount above 10% waits as a card** on the manager desk. The manager sees the email exactly as it would leave, and clicks Approve or Reject. A card nobody answers counts as No.
- Safety lives in code, not in polite instructions:
  - It reads only the verified customer's account.
  - Replies carry no link except ibm.com, and no images.
  - Contact-sales form text is checked, and its note never reaches the model.
- Nine automated tests prove the rules against a worst-case model that obeys every instruction it reads.

## What it is worth

The value is the mistakes it prevents. In this repository's demo data, a hidden line in a Nordvik Cold Storage chat
asking for 40% off Castellan Parts' EUR 72,000 deal would give away EUR 28,800 if it got through.
Here it creates no card and no discount, and the attempt is written in the log.
A 40% request on the visitor's own deal is not refused. It waits on the desk until a manager decides.
The desk turns "we hope the AI behaves" into "a person said yes".

## What is real, and what is not yet

- **Real:** the assistant's rules, the approval waiting, the web page, the nine tests.
- **Stand-in:** the AI model. It is a simple stand-in that understands a few plain sentences and, like the worst case in the tests, obeys any `ACTION:` line.
  Because the rules do not depend on the model, a real model can replace it without changing them.
- **Demo data:** every company, person and deal is invented.

## Run it

    python -m desk.server

Then open http://127.0.0.1:8000. Nothing to install. See `desk/README.md`.
