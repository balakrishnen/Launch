# KA-250 humanoid leg actuator (fictional)

Kinetra Robotics is a fictional humanoid maker that builds its own leg actuators and sells them to other humanoid OEMs.
Specifications are plausible for a knee or hip joint of a full-size bipedal humanoid; nothing here describes a real product.

- Rotary quasi-direct-drive actuator for knee and hip pitch. 12 per robot (6 per leg), 28 actuators in the whole robot.
- Torque: 250 Nm peak for 2 s (stairs, push recovery, standing up), 90 Nm continuous at 40 °C ambient in still air, winding at or below 130 °C.
- Speed: 18 rad/s at 60 Nm on a 48 V bus. Back-drive torque at or below 1.5 Nm unpowered. Backlash at or below 6 arcmin over life.
- Mass at or below 2.4 kg including the drive and connectors. IP54. Noise at or below 55 dBA at 1 m while walking.
- Motor: frameless PMSM, 96 mm OD, 24 slots / 20 poles, N42SH magnets, Kt about 0.37 Nm/A.
- Reduction: single-stage 15:1 planetary, nitrided ring gear, crossed-roller output bearing. Chosen over cycloid and strain-wave drives for back-drivability and impact tolerance.
- Sensing: 17-bit magnetic encoder on the rotor; 19-bit inductive absolute encoder on the output (no homing); phase currents; two winding PT1000s.
- Drive: integrated 48 V GaN inverter, 50 A peak / 20 A continuous, 40 kHz FOC on a dual-core lockstep MCU.
- Communication: EtherCAT, CiA 402, distributed clocks, 1 kHz cyclic synchronous torque, 250 µs or less from command to current.
- Safety: STO (two channels, 10 ms or less, SIL 2 / PL d) and SS1 to a crouch posture in 1.5 s or less before STO, so the robot does not fall. Brake decision open.
- Life: 20 million gait cycles L10 (about 10,000 h of walking). Survives a 375 Nm impact torque and 50 g shock in a fall.
- Standards: ISO 10218-1:2025, ISO/CD 25785-1 (committee draft for dynamically stable industrial mobile robots), ISO 13849-1:2023, IEC 61800-5-1, IEC 61800-5-2, IEC 61800-3, IEC 60034-1, IEC 60529, EU Machinery Regulation 2023/1230, RoHS/REACH.
- Manufacturing: CM in Penang. Magnet bonding in a segregated room, vacuum potting of the stator, end-of-line dynamometer with Kt calibration, encoder offsets and a thermal step in 240 s or less.
- Business: $1,150 per actuator, $480 target cost, 60k units/yr in year 2 rising to 140k, launch January 2028.
