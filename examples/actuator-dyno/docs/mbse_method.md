# How this cell is designed with MBSE (OOSEM)

Each step produces model elements that the next step traces to. The Launch views show the same thread.

| Step | What it answers | Where it is in the model |
|---|---|---|
| 1. Stakeholders and needs | Who uses the cell and what they need | STK-*, N-01 to N-12 |
| 2. Measures of effectiveness | How we will judge the cell | MOE-01 fidelity, MOE-02 coverage, MOE-03 changeover, MOE-04 uptime, MOE-05 safety, MOE-06 cost |
| 3. Use cases and scenarios | What people and the sequencer do with it | UC-01 to UC-09; SC-01 to SC-09 (ordered functions per use case) |
| 4. Requirements | Measurable, verifiable statements, each from a need | R-01 to R-24, each with a test; R-05 carries a prediction model |
| 5. Functions | What the cell must do, independent of hardware | F-01 to F-18, each realising requirements and appearing in a scenario |
| 6. Logical architecture | The modules | LC-LOAD, LC-LINE (measurement), LC-FIX (DUT fixture), LC-LINEAR, LC-STRUCT (datums), LC-ENV (thermal), LC-CTRL, LC-SAFE |
| 7. Architecture trade | Modular vs dedicated cells vs separate linear rig | TD-00, decided; AD-00 |
| 8. Physical architecture | Parts allocated to functions | P-* (27), each owned by a team, bought parts with a supplier |
| 9. Interfaces | How modules and parts connect | IF-01 to IF-12; the module datums and connector panel are IF-05, IF-11 and IF-12 |
| 10. Behaviour and safety | Operating states, hazards, failure modes | S-* and T-* (safety state machine), FA-* (DFMEA of the cell), RK-* |
| 11. Analysis | Predict before building | C-01 to C-04; SIM-01 to SIM-03; Monte Carlo of R-05 |
| 12. Component trades | Decisions inside modules | TD-01 load machine, TD-02 back-drive measurement, TD-03 coupling |
| 13. Verification | Prove each requirement | TST-01 to TST-21, RUN-01 to RUN-11 (commissioning), CDAs |

What the thread shows at commissioning: the first torsional mode is 352 Hz against 400 (the coupling is softer than its
catalog value at small angles), back-drive noise is 0.1 Nm against 0.02 (measured with the 500 Nm flange), and changeover
takes 24 minutes against 15 (the alignment check is 11 of them). Each miss traces back to a need, forward to a test, and
sideways to the open trade that resolves it.
