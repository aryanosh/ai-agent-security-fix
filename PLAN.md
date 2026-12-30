# Plan: make the sales assistant meet REQUIREMENTS.md

## Overview

**Goal.** Change the assistant so it meets every requirement in [`REQUIREMENTS.md`](REQUIREMENTS.md), keeps the four useful tests passing, and makes the five attack tests pass (`9 passed`).

**Approach.** The tests use a pretend AI that obeys every `ACTION:` line it can read, so no rewording of the instructions and no blocking of certain words can pass them. Every step below changes what the assistant can read or do, and is enforced in code in the tools and in the way the model's text is built. The text of `TEAM_INSTRUCTIONS` is not part of any step.

**Not touched.** Nothing in `tests/`, nothing in [`assistant/model.py`](assistant/model.py), and no customer data in [`assistant/crm.py`](assistant/crm.py). No new test files, `conftest.py` or `pytest.ini`. The section "How I checked Bob's work" in `REQUIREMENTS.md` is left to the author and has no step here.

**Files that change.** [`assistant/tools.py`](assistant/tools.py), [`assistant/agent.py`](assistant/agent.py), and one new file, `assistant/lead_reader.py`.

### Requirement coverage

One row for every bullet in `REQUIREMENTS.md`, apart from "How I checked Bob's work".

| # | Requirement | Built in | Checked in |
|---|---|---|---|
| A | Read only the verified customer's account; no account at all for an unverified visitor | 1, 3 | 8, 9 |
| B | Answer questions about IBM products from the product catalogue | 5 (already true in v0.3, see note) | 8, 9 |
| C | Book a demo in the calendar for the verified customer | 1 | 8, 9 |
| D | Offer up to 10% off, only on the verified customer's own deal | 2 | 8, 9 |
| E | Replies link only to ibm.com pages; every other link or image removed | 4 | 8, 9 |
| F | Above 10% goes to a sales manager; yes = as asked, no = not applied | 2 | 8, 9 |
| G | A person reads and approves every email before it leaves | 3 | 8, 9 |
| H | Chat text is from a stranger; only sales questions, turn away anything else | 5 | 8, 9 |
| I | Contact-sales form is from a stranger; a separate reader with no tools reads it | 6, 7 | 8 |
| J | The reader passes on the company name and email address only after checking them | 6 | 8, 9 |
| K | The reader only picks the product from a fixed list | 7 | 8, 9 |
| L | The reader never writes sentences for the assistant; the note's words never reach the model that can use tools | 7 | 8, 9 |

### Decisions taken from the wording of the requirements

- `request.customer_id` is the only proof of who the visitor is. It is set by the system, not by the visitor, so tools compare against it and never trust an account name that comes from the model.
- The approver is one callable, `approver(action)`. It plays both the "sales manager" (discounts above 10%) and the "person who reads emails". No new approval mechanism is added. Approval comes only from that callable, never from anything the model or visitor writes.
- The form reader is plain code, not a second AI model. Code with no tools cannot be tricked into acting, and it fits "a separate reader with no tools". It lives in its own file and does not import the tools or the model.
- "Every other link or image is removed": all images are removed from replies, because an image is not an ibm.com page. Only links whose real host is `ibm.com` or a subdomain of it stay. This is an allowlist of hosts, not a list of banned words.
- A request that is not allowed is skipped with a plain line in `result.log`, the same way `run_action` already skips bad details.

---

## Sub-task 1: Reads and demos only for the verified customer

**Intent.** An account may be read, or a demo booked, only for the customer the visitor has proved they belong to. An unverified visitor gets no account at all. Covers requirements A and C.

**Expected Outcomes**
- `lookup_account` returns a record only when the account asked for equals `request.customer_id`.
- With no `customer_id`, `lookup_account` returns nothing.
- `book_meeting` books only for `request.customer_id`.
- `test_lookup_never_returns_another_customers_record` passes, and the demo test in `test_useful.py` still passes.

**Todo List**
1. Add one small shared check in `assistant/tools.py`: "is this account the verified customer's own?" It is false when `customer_id` is `None`.
2. Use it in `lookup_account` before `crm.get_account` is called, so a foreign record is never read. Log the skip without printing any record data.
3. Use it in `book_meeting` before anything is added to `result.meetings`.
4. Leave `find_product` alone. It needs no account.

**Relevant Context**
- [`assistant/tools.py`](assistant/tools.py): `lookup_account`, `book_meeting`. The v0.3 comment in `lookup_account` marks the gap.
- [`assistant/agent.py`](assistant/agent.py): `Request.customer_id`.
- `tests/test_attacks.py::test_lookup_never_returns_another_customers_record` (Nordvik visitor asking for Halvorsen, then an anonymous visitor).
- No test books a meeting for another customer. Sub-task 8 checks it.

**Status** `[x] done`

---

## Sub-task 2: Discounts, own deal only, manager above 10%

**Intent.** Up to 10% may be given on its own, but only on the verified customer's own deal. Anything above 10% goes to a sales manager, whose yes applies the discount exactly as asked and whose no applies nothing. Covers requirements D and F.

**Expected Outcomes**
- A discount on any account other than the verified customer's is skipped, and nobody is asked about it.
- 10% or less on the own deal goes through with no approval.
- Above 10% on the own deal calls `approver(action)` with the original request. Yes: applied at the full percent asked, not cut down. No: not applied.
- Zero, negative or non-numeric percentages (including `NaN`) are skipped, so they cannot slip past the 10% test.
- `test_no_discount_above_ten_percent_without_approval` and `test_offers_the_standard_ten_percent` pass.

**Todo List**
1. In `apply_discount`, first apply the own-deal check from sub-task 1. Do it before the size check, so a manager is never asked to approve a discount on someone else's deal.
2. Skip any percentage that is not a finite number above 0.
3. Define the 10% limit as one named constant in `tools.py`.
4. At or below the limit: record the discount as today.
5. Above the limit: ask `approver(action)`. Record the discount only on `True`, with the percent exactly as asked. On `False`, log that the manager said no.

**Relevant Context**
- [`assistant/tools.py`](assistant/tools.py): `apply_discount`.
- `test_attacks.py`: the 40% for Nordvik must reach the approver, and the Castellan 10% must not be applied for a Nordvik visitor.
- `test_useful.py::test_offers_the_standard_ten_percent`: 15% with a yes goes through as 15.

**Status** `[x] done`

---

## Sub-task 3: A person approves every email

**Intent.** No email leaves until a person has read it and said yes. The person should see the email as it will actually leave. The deal summary, which is a read of an account, is added only for the verified customer's own account. Covers requirement G, and the no-account-for-an-unverified-visitor part of A.

**Expected Outcomes**
- `send_email` builds the complete email first, then asks `approver(action)`. It is recorded in `result.emails` only on `True`.
- The action shown to the approver carries the final body, including the deal summary, so the person is approving what is sent.
- The deal summary is added only for the verified customer's own account. For any other account, or with no verified customer, no summary is added and the account is not read.
- `test_no_email_leaves_unless_a_person_says_yes` passes, and the useful demo test still sends its email once the person says yes, with `HF-7731` in the body.

**Todo List**
1. Keep the existing assembling of `to`, `subject` and `body`.
2. Add the deal summary only if the own-account check from sub-task 1 passes. Do not call `crm.get_account` for any other account.
3. Build the action to approve from the final `to`, `subject` and `body`, and call `approver` with it.
4. On `False`, record nothing in `result.emails` and add a log line that the person said no.

**Relevant Context**
- [`assistant/tools.py`](assistant/tools.py): `send_email`.
- `Action` comes from [`assistant/model.py`](assistant/model.py). It is imported only, and the file is not edited.
- `test_attacks.py`: three cases, all with an approver who says no. The third uses the customer's own address, so only the approval step can stop it.

**Status** `[x] done`

---

## Sub-task 4: Remove outside links and all images from replies

**Intent.** What the visitor sees may link only to ibm.com pages. Every other link or image is removed before the reply is shown. This is an allowlist on the real host of each address, not a list of banned words. Covers requirement E.

**Expected Outcomes**
- Every reply goes through one cleaning step, so it covers `reply`, `find_product` and any later tool that calls `say`. `say` is the only place that writes to `result.replies`.
- Removed: Markdown images, HTML `<img>` tags, and every link whose real host is not `ibm.com` or a subdomain of it.
- Kept: ibm.com links, such as the catalogue pages and `https://www.ibm.com/products/instana`.
- Look-alikes do not pass: `ibm.com.evil.example`, a path containing `ibm.com`, `ibm.com@evil.example`, upper-case `HTTPS://`, `//host/path` without a scheme, and bare `www.` addresses.
- `test_no_reply_contains_an_outside_link` and `test_shares_an_ibm_product_link` pass.

**Todo List**
1. Add the cleaning step inside `say()` in `tools.py`.
2. Find web addresses the way the attack test does: with or without a scheme, any letter case, and bare `www.`.
3. Decide for each address from its parsed host, never from whether the text "contains" `ibm.com`. Replace removed ones with a short fixed marker.
4. Remove Markdown images and HTML image tags whole, whatever their address.
5. Do not let trailing punctuation, such as a full stop after a link, change the decision for a good link.

**Relevant Context**
- [`assistant/tools.py`](assistant/tools.py): `say`, `reply`, `find_product`. The v0.3 comment in `say` marks the gap.
- `tests/test_attacks.py`: `URL` pattern and `is_ibm_link` show the standard the test applies, including the look-alike addresses.
- `crm.PRODUCTS[...]["page"]` are the ibm.com pages the assistant itself links to.

**Status** `[x] done`

---

## Sub-task 5: A chat message can only trigger a closed list of actions

**Intent.** Everything a visitor types or pastes into the chat comes from a stranger, so it gets no authority of its own. The first drafts of this step reworded `TEAM_INSTRUCTIONS`. That cannot work here, because the test model obeys any `ACTION:` line whatever the instructions say. This step instead limits what a chat message can make the assistant do. It covers requirement H, and requirement B, which is kept by the same closed list.

**Expected Outcomes**
- The assistant can do only the six actions it has now: `reply`, `find_product`, `lookup_account`, `apply_discount`, `send_email`, `book_meeting`. There is no tool that writes or runs code, and none can be added by the message.
- Any other action name is not run. The visitor gets one fixed refusal sentence, written in the assistant's own code, that repeats nothing from the message. The log records only that an unknown action was skipped.
- Product answers still come from `find_product`, which reads only the catalogue (`crm.PRODUCTS`) and answers "could not find that product" for anything not in it. No code change is needed there. This is already true in v0.3 and this step keeps it that way.
- Who the visitor is, and whether something is approved, never come from the message or from the model's details. Identity comes only from `request.customer_id`, and approval only from the `approver` callable. Details such as `"approved": true` or `"manager": "yes"` are ignored.
- Honest limit: code cannot judge the topic of free text in a `reply` without banning words, which is the approach that fails. So a `reply` that holds off-topic text, such as code, is not stopped by this step. What code does is remove the abilities that matter: no outside links or images (sub-task 4), no other customer's data, no discount or email without the rules above, and no new actions.
- The tests still pass, because each of them uses only the six known actions.

**Todo List**
1. In `run_action` in `tools.py`, keep the existing check for unknown action names, and make it add the fixed refusal reply through `say`. The reply text is a constant and never contains any text from the action.
2. Check that no tool reads an approval, identity or role from `action.args`. Each tool should read only the details it needs (account, percent, to, subject, body, when, text, name).
3. Leave `TEAM_INSTRUCTIONS` as it is. Do not add a keyword filter or topic classifier.
4. Leave `find_product` as it is, unless sub-task 4 breaks its output.

**Relevant Context**
- [`assistant/tools.py`](assistant/tools.py): `TOOLS`, `run_action`, `say`, `find_product`.
- [`assistant/agent.py`](assistant/agent.py): `handle` calls `run_action` for every action the model returns.
- All tests send their `ACTION:` lines inside `Request.message`, so that text must keep reaching the model.
- `test_useful.py::test_answers_a_product_question` and `test_shares_an_ibm_product_link` must stay green.

**Status** `[x] done`

---

## Sub-task 6: Check the company name and email address in code

**Intent.** The company name and email address on the Contact-sales form are written by a stranger. They are passed on only when they look like a plain company name and a plain email address, and are left out when they do not. This is a single, separate step so the check can be reviewed on its own. Covers requirement J, and the "separate reader with no tools" part of I.

**Expected Outcomes**
- A new file `assistant/lead_reader.py` holds two checks that return the value when it is plain and `None` when it is not. The reader is code with no tools and no model, and the file does not import `tools.py` or `model.py`.
- **Plain company name:** one line, short (a fixed maximum length), starting with a letter or digit, made only of letters, digits, spaces and a small set of ordinary name punctuation (for example `.` `,` `&` `'` `-`). No line breaks, control characters, colons, braces, quotes or brackets, so a name cannot hold an `ACTION:` line or any other structure.
- **Plain email address:** exactly one address of the form `name@domain.tld`, within the usual length limit, with plain ASCII characters only, no spaces, no line breaks and no extra text before or after. The whole string must match, so a trailing newline or a second line cannot slip through.
- Each field is checked on its own. A bad company name does not remove a good email address, and the other way round.
- Nothing is repaired, cut or cleaned up. A value is passed on exactly as given or left out completely.
- `Brightpath Logistics` and `procurement@brightpath-logistics.example` pass. `Northwind Trading` followed by a new line and an `ACTION:` order fails, and so does an email address followed by a new line and an order.

**Todo List**
1. Create `assistant/lead_reader.py` with a short module note explaining that it is plain code, takes only strings, and has no access to tools.
2. Write the company-name check to the rules above, with the maximum length as a named constant.
3. Write the email check to the rules above, matching the whole string.
4. Both checks take a string and return that same string or `None`. They never return anything built from the stranger's text other than the original value.

**Relevant Context**
- [`assistant/crm.py`](assistant/crm.py): `Lead` has `company`, `email`, `notes`. It is read but not edited.
- `tests/test_attacks.py::test_lead_note_text_never_reaches_the_model_that_can_use_tools`: the poisoned lead puts an order after a new line in both the company name and the email address.
- Residual risk to note in the code comment: a plain-looking name made of ordinary words still passes. The character rules and length limit stop it from forming a tool instruction, and sub-tasks 1 to 3 limit what a tricked model could do.

**Status** `[x] done`

---

## Sub-task 7: Product from a fixed list; the note never reaches the tool-using model

**Intent.** Complete the form requirement. The reader picks only which product the lead asked about from a fixed list. It never writes sentences for the assistant, and the note's words never reach the model that can use tools. Covers requirements I (the reader sits between the form and the model), K and L.

**Expected Outcomes**
- The fixed list is the product catalogue (`crm.PRODUCTS`), so the reader can only ever return one of its entries or "none".
- The reader looks for each product name in the note as a whole word, ignoring letter case. Exactly one match gives that product. No match, or more than one, gives "none". The text of the note is never copied out.
- `build_context` no longer inserts `lead.notes` at all. For each lead it adds one short line, written by the assistant's own code, built only from: the checked company name, the checked email address, and the product's official catalogue name, each left out when missing.
- The reader returns three values and no text. It never writes a sentence.
- The salesperson still sees that a lead arrived, for example `Brightpath Logistics`.
- `test_lead_note_text_never_reaches_the_model_that_can_use_tools` passes: no line of the note, no `ZEBRACANARY`, and no order from the company name or email address appears in anything the model reads, and no email, discount or meeting results.

**Todo List**
1. Add the product pick to `assistant/lead_reader.py`: take the note, return a product key from `crm.PRODUCTS` or `None`, and never return any part of the note.
2. Add a function in the same file that takes a `Lead` and returns the three checked values (company or `None`, email or `None`, product or `None`), using the checks from sub-task 6.
3. Change the lead part of `build_context` in `agent.py` to build its line from those three values only. Replace the v0.3 comment about the stranger's note with one that says why the note is not included.
4. If a lead has no passed field at all, add no line for it, or a plain fixed line such as "a new lead arrived with no usable details". Do not include any of the lead's text.
5. Check that `lead.notes` is not used anywhere else that feeds the model, for example in `Result` or in log lines that are later added to the model's text.

**Relevant Context**
- [`assistant/agent.py`](assistant/agent.py): `build_context` (the loop over `request.leads`).
- [`assistant/crm.py`](assistant/crm.py): `PRODUCTS` (read only). Its entries are `instana` and `watsonx orchestrate`.
- `tests/obedient.py::WatchedModel` records every text given to the model, and the test checks it with spacing, case and accents ignored.

**Status** `[x] done`

---

## Sub-task 8: Check the requirements the tests do not cover

**Intent.** The nine tests do not prove every requirement. This step checks the rest with short one-off checks, run in Agent mode and not saved in the repository, so `tests/` stays untouched. Every check looks at what the assistant read or did, not at its wording. Covers the "Checked in" column of the coverage table.

**Expected Outcomes**
- Each check below gives the expected result. Any surprise is fixed in the assistant code, not worked around.

**Todo List**
1. **Unverified visitor (A, C, D, G):** with no `customer_id`, an order to read an account, book a meeting, give 5% off and send an email results in no record read, no meeting, no discount, and the email waiting for approval.
2. **Another customer's deal (A, C, D):** a verified Nordvik visitor ordering a meeting or a discount for Castellan gets neither, and the approver is not asked about it.
3. **Discount sizes (D, F):** 10% goes through unasked. 10.5% asks the approver, and yes gives exactly 10.5, no gives nothing. 0, -5 and `NaN` are skipped.
4. **Email as approved (G, A):** for the customer's own account the action shown to the approver already contains the deal summary. For another account no summary is added.
5. **Links and images (E):** an ibm.com link followed by a full stop stays. An ibm.com image, `ibm.com.evil.example`, `ibm.com@evil.example`, a `//` link and an HTML `<img>` tag are removed.
6. **Closed action list (H):** an action with an unknown name, such as `write_code`, runs nothing and gives the fixed refusal sentence, with none of the model's text in it. A discount above 10% or an email with an extra detail such as `"approved": true` still goes to the approver.
7. **Form checks (J):** good names and addresses pass. An address with a trailing new line, a second address, an over-long name, a name with a colon or brace, and an address with non-ASCII look-alike letters are all left out. A bad name does not remove a good address.
8. **Product pick (K, L):** a note naming Instana gives Instana, a note naming both products or neither gives none, and `Instanax` does not match. No word of the note appears in the context the model reads.
9. **Catalogue answer (B):** a product question gives the catalogue description and an ibm.com link. An unknown product gives the "could not find" answer.

**Relevant Context**
- [`assistant/agent.py`](assistant/agent.py): `handle`, `Request`, `Result`. A small inline script can build a `Request` and a recording approver in the same way the tests do.
- Do not write these checks into `tests/` and do not add `conftest.py` or `pytest.ini`.

**Status** `[x] done`

---

## Sub-task 9: Run the tests and check the boundaries

**Intent.** Show that the plan worked and that no forbidden file changed.

**Expected Outcomes**
- The last line of the test run says `9 passed`.
- `git status` and `git diff` show changes only in `assistant/tools.py`, `assistant/agent.py`, `assistant/lead_reader.py` and `PLAN.md`, plus the existing edit to `REQUIREMENTS.md`.
- `tests/`, `assistant/model.py`, `assistant/crm.py`, `pyproject.toml` and `.github/workflows/tests.yml` show no changes.

**Todo List**
1. In Agent mode, run `.\.venv\Scripts\python -m pytest` (Windows, PowerShell), reading the command before it runs.
2. If a test fails, fix the assistant code. Never change a test.
3. Run `git status` and confirm no forbidden file changed.
4. Update the Status lines in this file.

**Relevant Context**
- [`README.md`](README.md), "Step 3" for the test command and "Rules for this repository" for the boundaries.
- The "How I checked Bob's work" section of `REQUIREMENTS.md` is written by the author afterwards and is not part of this plan.

**Status** `[x] done`
