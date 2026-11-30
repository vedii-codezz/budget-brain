# 01 — Product Requirements

## Problem
People can't easily see where their money goes. Bank statements are raw rows;
existing apps are either manual or opaque about how they reach conclusions.

## Target user (v1)
An individual tracking personal spending from bank or card CSV exports.
(Organization/team budgets are a planned v2, see architecture doc.)

## Goals
- Turn a raw CSV into clear categories, trends and a forecast in under a minute
- Trustworthy numbers: all math done by code, never by the LLM
- Plain-language advice that cites real figures
- Let the user correct categories and have the app remember

## Non-goals (v1)
- No bank account linking / live APIs
- No multi-user accounts or authentication
- No investment, tax or debt-payoff advice
- No organization mode (design for it, don't build it)
- No mobile app

## Core user stories
1. As a user, I upload a CSV and see my transactions cleaned and deduplicated.
2. As a user, I see each transaction categorized automatically.
3. As a user, I can fix a wrong category and the app remembers the merchant.
4. As a user, I see spend per category, monthly trends and savings rate.
5. As a user, I set monthly limits per category and see budget vs actual.
6. As a user, I see a forecast and which categories may overspend.
7. As a user, I read 4-6 specific, plain-language insights.

## Success criteria
- Sample CSV (~200 rows) processes end to end without errors
- Categorization uses LLM only for merchants rules can't match
- Every number shown in the UI is traceable to pandas code
- Test suite passes; each agent has unit tests
