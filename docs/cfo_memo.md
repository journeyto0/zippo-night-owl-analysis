# CFO Memo — Night Owl Free-Delivery Experiment

**Decision:** Pilot cautiously with city-level guardrails, not as an unconditional rollout.

**Evidence**
1. **Frequency increased:** Free delivery produced 1.0412 night orders per assigned user versus 1.0092 for control, a 3.18% lift.
   The normal-approximate 95% confidence interval for frequency is 0.0086–0.0555 additional night orders per user and the p-value is 0.0075.
2. **Night economics remain weak:** Night contribution margin per order is 20.04 INR, versus 92.24 INR for day orders. Hyderabad is the worst city at -0.40 INR per night order.
   At randomized-user level among night purchasers, mean per-user CM/order is 18.47 INR for free delivery versus 22.29 INR for control; difference -3.82 INR (95% CI -5.15 to -2.50, approximate p<0.001).
3. **The assignment is nearly balanced but not exact 1:1:** 20,902 control users versus 21,098 free-delivery users. The experiment still uses both full user denominators, including zero-order users.

**Risk / guardrail**
- Conversion rose from 56.12% to 56.47%, an absolute 0.36-point difference. The approximate 95% confidence interval is -0.593 to 1.304 percentage points (p=0.463), crossing zero; freeze expansion if conversion fails to improve in a powered follow-up.
- The treatment-versus-control change from the first four to last four weeks was -0.0037 orders per user-week (95% CI -0.0083 to +0.0009, p=0.112), directionally consistent with a small fading effect but not conclusive.
- Night-store fixed costs are charged across 912 store-nights; 14,455 night orders occurred at non-enabled stores and are excluded from the fixed night-store charge.
- UTC interpretation for offset-free timestamps materially affects midnight classification; treat the requested UTC assumption as a sensitivity and revisit if source semantics change.

**Recommendation:** Extend for four more weeks in Mumbai and Bengaluru, hold Gurugram and Hyderabad under active cost review, and require margin, conversion, and confidence checks at each gate.
