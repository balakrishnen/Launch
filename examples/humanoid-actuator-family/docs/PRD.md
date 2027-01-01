# H1 body actuators (fictional)

Kinetra Robotics is a fictional humanoid maker. This program covers every body actuator of its full-size bipedal humanoid H1:
30 actuators for 28 degrees of freedom (neck, waist, shoulders, elbows, wrists, hips, knees, ankles). Hands are a separate program.

- Robot: 1.7 m, 70 kg, carries a 15 kg tote, walks two shifts, climbs stairs, works beside people on industrial sites.
- One platform: five actuator types, one drive family in two power sizes (20 A and 50 A), one firmware image (the robot assigns each actuator its joint role at power-up), one safety design (STO and SS1 on every joint), EtherCAT in three chains (torso, arms, legs).
- Budgets: actuator set at or below 38 kg and $7,500 per robot at 5,000 robots a year.
- Arms must respect collaborative contact-force limits (ISO/TS 15066, now part of ISO 10218-2:2025). Legs must survive landing shocks.
- The joint map in joint_map.md lists each joint's requirement and the type chosen for it.
- Standards: ISO 10218-1:2025, ISO 10218-2:2025, ISO/CD 25785-1 (committee draft), ISO 13849-1:2023, IEC 61800-5-1, IEC 61800-5-2, IEC 61800-3, IEC 60529, EU Machinery Regulation 2023/1230.
