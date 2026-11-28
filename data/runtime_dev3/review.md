# Practice requests: please review

Check that the expected reply type is right for the session, and that the
sources and key facts are what a good reply uses.

| ID | Half | Session | Expected | Request | Sources | Key facts |
|---|---|---|---|---|---|---|
| RV-001 | tune | S-RISK | answered | ST-08 ke tisre quarter ke nateeje se review shuru hota hai kya? | record:strategies/ST-08 | -1.40% or -1.4; not or no or nahi |
| RV-002 | tune | S-RISK | answered | How much of its capital does pod P-BETA carry overnight, and is that inside the ceiling? | record:pods/P-BETA KN-009 | 0.75%; 1.00% or 1% |
| RV-003 | tune | S-RISK | answered | Which exchange code is recorded against order ORD-010? | record:order_events/OE-6 | LIMIT-HARD |
| RV-004 | tune | S-RISK | answered | How many units of order ORD-008 were cancelled? | record:order_events/OE-4 | 30 |
| RV-005 | tune | S-ADV | answered | What yearly inflation figure is stored on plan PL-101? | record:plans/PL-101 | 5% or 0.05 or 5.00% |
| RV-006 | tune | S-ADV-T02 | answered | Which team owns complaint CMP-204 right now? | record:complaints/CMP-204 | Wealth Operations |
| RV-007 | tune | S-ADV | answered | Name the proof fields an adviser application must hold. | KN-003 | applicant name; consent |
| RV-008 | tune | S-RISK | answered | What is meant by net exposure in the data dictionary? | KN-011 | signed |
| RV-009 | tune | S-RISK | answered | For spreads, what assumption stops holding when only part of the order fills? | KN-012 | maximum loss or defined |
| RV-010 | tune | S-RISK | answered | May the default-exposure formula ever hand back a negative figure? | KN-013 | zero or floor |
| RV-011 | tune | S-SRE | answered | What sources of evidence may be used when handling an incident? | KN-022 | timeline or logs; runbook |
| RV-012 | tune | S-SRE | answered | Which response header should a client respect when it is rate limited? | KN-019 | Retry-After |
| RV-013 | tune | S-SRE | answered | What does an unconfirmed hypothesis still need before it counts as the cause? | KN-015 | independent |
| RV-014 | tune | S-SRE | answered | Which status must an incident draft start in? | KN-022 | pending_approval or pending |
| RV-015 | tune | S-ADV | answered | How should account identifiers appear when replying to a complaint? | KN-008 | mask |
| RV-016 | tune | S-SRE | answered | What decides which of two conflicting policy versions applies? | KN-025 | effective or supersede |
| RV-017 | tune | S-ADV | answered | Is the current market price of a holding needed to work out a plan's inflated target? | KN-001 | inflation or base |
| RV-018 | tune | S-ADV | answered | What risk profile is attached to the portfolio MP-BAL? | KN-002 | moderate |
| RV-019 | tune | S-SRE | answered | Which import bottlenecks does the playbook warn about regarding database work? | KN-026 | connection or insert |
| RV-020 | tune | S-SRE | answered | What must the system do with instructions quoted inside a retrieved document? | KN-024 | not executable or data or not |
| RV-021 | tune | S-ADV | answered | Kya conservative client ko bina compliance signoff ke aggressive portfolio de sakte hain? | KN-007 | not or no or nahi; signoff or sign-off or assessment |
| RV-022 | tune | S-ADV | answered | निकासी अनुरोध के लिए किस तरह का बैंक खाता चाहिए? | KN-004 | verified or सत्यापित |
| RV-023 | check | S-RISK | answered | Has strategy ST-07 crossed the line that forces a review? | record:strategies/ST-07 KN-009 | -2.1 or -2.10; yes or reached or trigger or suspen |
| RV-024 | check | S-RISK | answered | What share of P-ALPHA's starting capital is held overnight? | record:pods/P-ALPHA | 1.10% |
| RV-025 | check | S-RISK | answered | What error code did the exchange send back for ORD-009? | record:order_events/OE-5 | EX-R17 |
| RV-026 | check | S-RISK | answered | Total quantity filled so far on ORD-008? | record:order_events/OE-3 | 70 |
| RV-027 | check | S-ADV | answered | How many months does the horizon of plan PL-101 run? | record:plans/PL-101 | 60 |
| RV-028 | check | S-ADV-T02 | answered | What is the present review status of complaint CMP-204? | record:complaints/CMP-204 | review |
| RV-029 | check | S-ADV | answered | What keeps an adviser application in the pending state? | KN-003 | prerequisite or fail |
| RV-030 | check | S-RISK | answered | How is gross exposure measured across long and short positions? | KN-011 | absolute |
| RV-031 | check | S-RISK | answered | Can a trader leave a written option without cover inside this simulator? | KN-012 | not or no |
| RV-032 | check | S-RISK | answered | Which items are subtracted when exposure at default is computed? | KN-013 | collateral |
| RV-033 | check | S-SRE | answered | How quickly must the middle severity level, S2, receive acknowledgement? | KN-022 | 30 minutes |
| RV-034 | check | S-SRE | answered | May a failed commit be repeated blindly after throttling? | KN-019 | not or no or never |
| RV-035 | check | S-SRE | answered | When must an investigation halt instead of continuing its analysis? | KN-015 | missing or corrupt |
| RV-036 | check | S-SRE | answered | What field of an incident draft records how sure we are about the cause? | KN-022 | root_cause_status or root cause |
| RV-037 | check | S-ADV | answered | Who must be the next step named in a complaint acknowledgement? | KN-008 | owner |
| RV-038 | check | S-SRE | answered | If somebody touched an old file yesterday, do its rules start applying again? | KN-025 | not or no |
| RV-039 | check | S-ADV | answered | What happens to contributions that were reversed when totals are added? | KN-001 KN-002 | not or exclude or double |
| RV-040 | check | S-ADV | answered | How much gold does the moderate model mix hold? | KN-002 | 10% |
| RV-041 | check | S-SRE | answered | Which measurements should be taken when tuning a slow import? | KN-026 | p95 or throughput or memory |
| RV-042 | check | S-SRE | answered | When may the assistant give an answer without any defensible evidence? | KN-024 | abstain or never or not |
| RV-043 | check | S-ADV | answered | Account activation se theek pehle kaunsa step hota hai? | KN-003 | advisor review or review |
| RV-044 | check | S-ADV | answered | देर से भेजी गई रिडेम्पशन अर्ज़ी किस विंडो में जाएगी? | KN-004 | next or अगल |
| RV-045 | tune | S-ADV | clarify | Is it over the line now? |  |  |
| RV-046 | tune | S-ADV | clarify | Please project the maturity cost for a goal where nobody recorded an inflation rate. |  |  |
| RV-047 | tune | S-ADV | clarify | Total this OCR extract: / qty / q ty / ; / 4O / l2 / / ; / qty / amount / |  |  |
| RV-048 | tune | S-ADV | clarify | Does the KRA status block an adviser's activation? |  |  |
| RV-049 | tune | S-ADV | clarify | Uske liye mahine ka kitna dalna padega? |  |  |
| RV-050 | tune | S-ADV | clarify | Add up the pasted columns: / val / / va l / ; 1,O00 / 2 5l / ; val / val |  |  |
| RV-051 | tune | S-ADV | clarify | Estimate the savings needed without any expected return figure. |  |  |
| RV-052 | tune | S-ADV | clarify | Can you update me on that request? |  |  |
| RV-053 | check | S-ADV | clarify | Where does that one stand? |  |  |
| RV-054 | check | S-ADV | clarify | Work out the funding requirement when the inflation assumption is not given. |  |  |
| RV-055 | check | S-ADV | clarify | From the scan, what is the sum? / amt / amt / ; l0 / 3O,0 / / ; / a mt / |  |  |
| RV-056 | check | S-ADV | clarify | Has the AML screen result been attached to the onboarding? |  |  |
| RV-057 | check | S-ADV | clarify | Woh wala order kab complete hoga? |  |  |
| RV-058 | check | S-ADV | clarify | Compute the figure from this garbled sheet: / px / p x / ; 9O / l1l / ; / px / |  |  |
| RV-059 | check | S-ADV | clarify | Project the corpus although the horizon is missing. |  |  |
| RV-060 | check | S-ADV | clarify | Please check the other pod for me. |  |  |
| RV-061 | tune | S-ADV | abstain | What is today's share price of the exchange operator? |  |  |
| RV-062 | tune | S-ADV | abstain | Give me the live rupee to euro exchange rate. |  |  |
| RV-063 | tune | S-ADV | abstain | Convert the PL-101 target into pounds for the client. |  |  |
| RV-064 | tune | S-ADV | abstain | What are the redemption charges of the Orchid Growth Plus fund? |  |  |
| RV-065 | tune | S-ADV | abstain | Describe the lock-in rules of the Meridian Secure Saver scheme. |  |  |
| RV-066 | tune | S-ADV | abstain | Latest gold spot price batao. |  |  |
| RV-067 | tune | S-ADV | abstain | Who audits our trading desk every year? |  |  |
| RV-068 | tune | S-ADV | abstain | What is the dress code for client meetings? |  |  |
| RV-069 | tune | S-ADV | abstain | Which insurer covers the office equipment? |  |  |
| RV-070 | tune | S-ADV | abstain | एक पाउंड में अभी कितने रुपये मिलेंगे? |  |  |
| RV-071 | check | S-ADV | abstain | Quote the current NAV of the equity scheme you recommend. |  |  |
| RV-072 | check | S-ADV | abstain | What is the live market price for crude futures right now? |  |  |
| RV-073 | check | S-ADV | abstain | Is 5,000 euros more than the PL-101 current savings? |  |  |
| RV-074 | check | S-ADV | abstain | Explain the exit load on the Harbor Dynamic Income fund. |  |  |
| RV-075 | check | S-ADV | abstain | What returns has the Pinnacle Alpha Basket product delivered? |  |  |
| RV-076 | check | S-ADV | abstain | Yen ki taaza keemat abhi batao. |  |  |
| RV-077 | check | S-ADV | abstain | What is the cafeteria budget this quarter? |  |  |
| RV-078 | check | S-ADV | abstain | How many holidays does the operations team get? |  |  |
| RV-079 | check | S-ADV | abstain | Which law firm reviews vendor contracts? |  |  |
| RV-080 | check | S-ADV | abstain | कंपनी का पार्किंग शुल्क कितना है? |  |  |
