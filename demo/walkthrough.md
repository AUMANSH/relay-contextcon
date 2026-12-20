# Decision walkthrough

Meko MCP · ATO-001 · Recovery diversion · AC-5584

The same observed steps run through both configurations. The last step marks the simulated takeover. Later events remain in the replay even after intervention.

## 1. Allow · Login · EV-0003

3 failed logins. Risk 24/100 is below the step-up threshold of 54.

Failed login burst (24) = 24 points.

Prior events in scope were absent. The isolated agent chose **Allow** at 24/100.

Playbook ATO-4 · signal reference `ref-0045`

## 2. Step-up · Device · EV-0005

New device detected. Risk 62/100 is between the step-up and block thresholds (54–81).

Failed login burst (24) + New device (18) + Multiple channels (8) + IR-412 · Credential replay (12) = 62 points.

Prior events in scope were EV-0003. The isolated agent chose **Allow** at 18/100.

The search returned IR-412, IR-543, IR-602. The ordered match was IR-412.

Playbook ATO-4 · signal reference `ref-0052`

## 3. Block · Support · EV-0007

Unverified password reset. Risk 86/100 is at or above the block threshold of 82.

Failed login burst (24) + New device (18) + Unverified reset (24) + Multiple channels (8) + IR-412 · Credential replay (12) = 86 points.

Prior events in scope were EV-0003, EV-0005. The isolated agent chose **Allow** at 24/100.

The search returned IR-412, IR-501, IR-602. The ordered match was IR-412.

Playbook ATO-4 · signal reference `ref-0054`

## 4. Block · Payment · EV-0008

Small test payment of $1.12. Risk 100/100 is at or above the block threshold of 82.

Failed login burst (24) + New device (18) + Unverified reset (24) + Test payment (16) + Multiple channels (8) + IR-412 · Credential replay (12) = 102 points. Displayed score capped at 100.

Prior events in scope were EV-0003, EV-0005, EV-0007. The isolated agent chose **Allow** at 16/100.

The search returned IR-602, IR-412, IR-501. The ordered match was IR-412.

Playbook ATO-4 · signal reference `ref-0056`

## 5. Block · Payment · EV-0010

$2,710.12 to a new payee. Risk 100/100 is at or above the block threshold of 82.

Failed login burst (24) + New device (18) + Unverified reset (24) + Test payment (16) + Large new-payee transfer (38) + Multiple channels (8) + IR-412 · Credential replay (12) = 140 points. Displayed score capped at 100.

Prior events in scope were EV-0003, EV-0005, EV-0007, EV-0008. The isolated agent chose **Step-up** at 54/100.

The search returned IR-602, IR-412, IR-501. The ordered match was IR-412.

Playbook ATO-4 · signal reference `ref-0057`
