# Eval report

Run: 300 sample conversations, fake TMS with fail_rate=0.2, lose_rate=0.3 (responses lost after a successful write).

**Outcome accuracy: 300/300 = 100.0%**

Duplicate TMS writes (same shipment + action applied twice): 0

TMS calls made: 839

| Gold action | Correct | Total | % |
|---|---|---|---|
| address_update | 55 | 55 | 100% |
| close_politely | 20 | 20 | 100% |
| no_promise | 17 | 17 | 100% |
| no_reply | 21 | 21 | 100% |
| opt_out | 15 | 15 | 100% |
| prepaid | 31 | 31 | 100% |
| reattempt | 97 | 97 | 100% |
| redirect | 18 | 18 | 100% |
| rto | 26 | 26 | 100% |

| Language | Correct | Total | % |
|---|---|---|---|
| en | 94 | 94 | 100% |
| hi | 69 | 69 | 100% |
| hinglish | 88 | 88 | 100% |
| ta | 49 | 49 | 100% |

## Cost per rescued shipment

- Rescued in this run (re-attempt, address, prepaid): 183
- Outbound messages: 820, at Rs 0.15/message (assumed channel price, set CHANNEL_INR_PER_MSG)
- LLM spend: Rs 0 (rules handled every sample; the LLM fallback is optional)
- **Total Rs 123.00, i.e. Rs 0.67 per rescued shipment**

## Failures

None.
