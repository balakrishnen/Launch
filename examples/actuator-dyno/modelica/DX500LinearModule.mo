within ;
model DX500LinearModule "DX-500 linear load module: ball-screw load actuator holding 10 kN on an LA-L that strokes at 250 mm/s"
  import SI = Modelica.Units.SI;
  import Modelica.Constants.pi;
  import Modelica.Mechanics.Rotational;
  import Modelica.Mechanics.Translational;
  import Modelica.Blocks;
  // load actuator (P-LINMOD)
  parameter SI.Length lead = 0.01 "ball screw lead";
  parameter Real eta = 0.9 "ball screw efficiency (friction modelled as a force loss)";
  parameter Real eta_ff = 0.9 "efficiency the controller's friction feedforward assumes";
  parameter Real k_fric = 1 "friction feedforward on (1) or off (0)";
  parameter SI.Torque T_motor_max = 24 "servo motor peak torque (sized for the module's 12 kN rating)";
  parameter SI.Inertia J_motor = 0.002 "servo rotor plus screw";
  parameter SI.Mass m_nut = 6 "nut, carriage and load cell";
  parameter SI.TranslationalSpringConstant k_screw = 2e8 "screw, nut and bearings, axial";
  parameter SI.TranslationalSpringConstant k_cell = 1e9 "load cell";
  parameter SI.TranslationalSpringConstant k_dut = 5e7 "LA-L output and its mount, axial";
  parameter SI.Mass m_dut = 2 "LA-L rod end and fixture";
  parameter SI.Time tau_i = 3e-4 "servo current loop";
  parameter Real k_w = 1.9 "servo velocity loop gain, Nm per rad/s (about 150 Hz)";
  parameter Real k_adm = 8e-6 "admittance: nut speed per newton of force error, m/s/N (about 50 Hz force loop)";
  parameter SI.Time Ti_F = 0.02 "force loop integral time";
  // test
  parameter SI.Force F_set = 10e3 "force set point (positive pushes the DUT in)";
  parameter SI.Velocity v_dut = 0.25 "DUT stroke speed";
  parameter SI.Time t_stroke = 0.4 "each stroke";
  parameter SI.Acceleration a_dut = 2.5 "LA-L stroke acceleration (250 mm/s in 100 ms)";
  parameter Real k_a = 1 "acceleration feedforward from the DUT command (rotor and screw reflected, plus nut and rod)";
  output SI.Force f_cell = -cell.f "load cell force, compression positive (MSL springs are positive in tension)";
  output SI.Force f_abs = abs(cell.f);
  output SI.Force f_err = f_cell - F_ref;
  output SI.Velocity v_rod = dutRod.v;
  output Real motor_util_pct = 100 * abs(torqueLimit.u) / T_motor_max;
  SI.Force F_ref = F_set * min(1, time / 0.1) "force ramps in over 100 ms, then held";
  SI.Velocity v_prof = if time < 0.3 then 0 else if time < 0.3 + t_stroke then v_dut else if time < 0.3 + 2 * t_stroke then -v_dut else 0;
  Blocks.Nonlinear.SlewRateLimiter stroke(Rising = a_dut, Falling = -a_dut, initType = Modelica.Blocks.Types.Init.InitialState) "trapezoidal stroke";

  Rotational.Components.Inertia rotor(J = J_motor, phi(start = 0, fixed = true), w(start = 0, fixed = true));
  Rotational.Sources.Torque motor;
  Translational.Components.IdealGearR2T screw(ratio = 2 * pi / lead);
  Translational.Components.SpringDamper screwStiff(c = k_screw, d = 2 * 0.05 * sqrt(k_screw * m_nut));
  Translational.Components.Mass nut(m = m_nut);
  Translational.Sources.Force friction "ball screw losses: (1 - eta) of the transmitted force, against the motion";
  Translational.Components.SpringDamper cell(c = k_cell, d = 2 * 0.05 * sqrt(k_cell * m_nut));
  Translational.Components.Mass dutRod(m = m_dut);
  Translational.Components.SpringDamper dutStiff(c = k_dut, d = 2 * 0.1 * sqrt(k_dut * m_dut));
  Translational.Sources.Speed dutDrive(exact = false, f_crit = 200) "the LA-L's own position loop moving its rod";
  Translational.Components.Fixed base;
  Blocks.Continuous.PI forcePI(k = k_adm, T = Ti_F, initType = Modelica.Blocks.Types.Init.InitialState);
  SI.AngularVelocity w_cmd "servo speed command";
  Blocks.Nonlinear.Limiter torqueLimit(uMax = T_motor_max);
  Blocks.Continuous.FirstOrder currentLoop(T = tau_i, initType = Modelica.Blocks.Types.Init.InitialState);
equation
  // admittance control: the nut follows the DUT's commanded motion (the cell controller commands the DUT over
  // EtherCAT, R-20) and the force error trims its speed; an inner servo velocity loop with torque feedforward for the
  // held force and for accelerating the rotor and screw
  forcePI.u = F_ref - f_cell;
  w_cmd = (stroke.y + forcePI.y) * 2 * pi / lead;
  // held force plus the screw friction the commanded direction will meet ((1 - eta) of the force, against the motion)
  torqueLimit.u = k_w * (w_cmd - rotor.w) + lead / (2 * pi) * (F_ref + k_fric * (1 - eta_ff) * abs(F_ref) * tanh(stroke.y / 1e-3))
                  + k_a * (J_motor * (2 * pi / lead) ^ 2 + m_nut + m_dut) * der(stroke.y) * lead / (2 * pi) "commanded acceleration of rotor, screw, nut and rod";
  connect(torqueLimit.y, currentLoop.u);
  motor.tau = currentLoop.y;
  connect(motor.flange, rotor.flange_a);
  connect(rotor.flange_b, screw.flangeR);
  connect(screw.flangeT, screwStiff.flange_a);
  connect(screwStiff.flange_b, nut.flange_a);
  friction.f = -(1 - eta) * abs(screwStiff.f) * tanh(nut.v / 1e-3);
  connect(friction.flange, nut.flange_a);
  connect(nut.flange_b, cell.flange_a);
  connect(cell.flange_b, dutRod.flange_a);
  connect(dutRod.flange_b, dutStiff.flange_a);
  connect(dutStiff.flange_b, dutDrive.flange);
  stroke.u = -v_prof;
  dutDrive.v_ref = stroke.y "the rod strokes in and out against the load";
  annotation(experiment(StopTime = 1.4, Interval = 1e-4, Tolerance = 1e-7), uses(Modelica(version = "4.0.0")));
end DX500LinearModule;
