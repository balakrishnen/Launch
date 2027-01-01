# H1 joint map (fictional)

30 body actuators give 28 degrees of freedom: the wrists and ankles each use two linear actuators in parallel for pitch and yaw or roll.
Hands are a separate program. Peak torques come from the whole-body simulation (SIM-01) plus 5 to 10 % margin.

| Joint | Per robot | Type | Peak | Continuous (40 °C) | Speed | Range |
|---|---|---|---|---|---|---|
| Neck yaw | 1 | RA-S | 8 Nm | 3 Nm | 6 rad/s | ±80° |
| Neck pitch | 1 | RA-S | 10 Nm | 4 Nm | 6 rad/s | -40° to +30° |
| Waist yaw | 1 | RA-M | 110 Nm | 40 Nm | 6 rad/s | ±90° |
| Waist pitch | 1 | RA-L | 220 Nm | 80 Nm | 5 rad/s | -15° to +60° |
| Shoulder pitch | 2 | RA-M | 110 Nm | 40 Nm | 12 rad/s | -180° to +60° |
| Shoulder roll | 2 | RA-M | 100 Nm | 35 Nm | 12 rad/s | -10° to +180° |
| Shoulder (upper-arm) yaw | 2 | RA-S | 28 Nm | 10 Nm | 15 rad/s | ±120° |
| Elbow pitch | 2 | RA-M | 90 Nm | 32 Nm | 14 rad/s | 0° to +145° |
| Wrist roll (forearm) | 2 | RA-S | 22 Nm | 8 Nm | 18 rad/s | ±170° |
| Wrist pitch and yaw (two linear in parallel) | 4 | LA-S | 1.5 kN | 0.5 kN | 120 mm/s | ±70° pitch, ±35° yaw |
| Hip yaw | 2 | RA-M | 100 Nm | 30 Nm | 10 rad/s | -45° to +60° |
| Hip roll | 2 | RA-L | 200 Nm | 70 Nm | 12 rad/s | -30° to +45° |
| Hip pitch | 2 | RA-L | 250 Nm | 90 Nm | 18 rad/s | -120° to +30° |
| Knee pitch | 2 | RA-L | 250 Nm | 90 Nm | 18 rad/s | 0° to +150° |
| Ankle pitch and roll (two linear in parallel) | 4 | LA-L | 8 kN | 2.5 kN | 200 mm/s | ±45° pitch, ±25° roll |

## Actuator types

| Type | Description | Per robot | Peak | Continuous | Mass (EVT) | Cost (EVT) |
|---|---|---|---|---|---|---|
| RA-S | RA-S small rotary (50 mm motor, 50:1 strain-wave) | 6 | 30 Nm | 12 Nm | 0.62 kg | $150 |
| RA-M | RA-M medium rotary (72 mm motor, 12:1 planetary) | 9 | 120 Nm | 45 Nm | 1.32 kg | $265 |
| RA-L | RA-L large rotary (96 mm motor, 15:1 planetary; the KA-250) | 7 | 250 Nm | 90 Nm | 2.56 kg | $532 |
| LA-S | LA-S small linear (ball screw, 60 mm stroke) | 4 | 1.5 kN | 0.5 kN | 0.36 kg | $92 |
| LA-L | LA-L large linear (planetary roller screw, 50 mm stroke) | 4 | 8 kN | 2.5 kN | 1.42 kg | $318 |

Set mass at EVT: 40.6 kg (budget 38 kg). Set cost at EVT: $8,649 (target $7,500).
