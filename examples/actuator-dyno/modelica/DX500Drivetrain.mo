within ;
model DX500Drivetrain "DX-500 cell: load machine under speed control, shaft line with slip clutch, RA-L on the test; torque capacity, speed ripple, e-stop and jam"
  import SI = Modelica.Units.SI;
  import Modelica.Constants.pi;
  import Modelica.Mechanics.Rotational;
  import Modelica.Blocks;
  // load machine and drive (P-LOAD, P-LDRV)
  parameter SI.Inertia J_load = 0.18 "load motor rotor";
  parameter SI.Torque T_load_max = 600 "load machine peak torque";
  parameter SI.Time tau_i = 3e-4 "drive current (torque) loop time constant";
  parameter SI.Torque T_fric = 2 "bearing and seal drag, load motor plus pedestal (assumed)";
  parameter Real kp_w = 60 "speed loop gain, Nm per rad/s (about 30 Hz with the whole line)";
  parameter SI.Time Ti_w = 0.02 "speed loop integral time";
  parameter Real k_ff = 0 "torque feedforward from the torque flange into the load torque command (0: speed loop only)";
  parameter SI.Time tau_ff = 5e-4 "feedforward path: flange amplifier and 10 kHz controller filtering";
  // shaft line, revised per TD-03: metal bellows couplings, aluminium adapter; slip clutch between the torque flange and the adapter
  parameter SI.Inertia J_cpl = 0.004;
  parameter SI.RotationalSpringConstant k_cpl = 320e3 "each coupling (metal bellows)";
  parameter SI.RotationalSpringConstant k_shaft = 600e3;
  parameter SI.Inertia J_shaft = 0.0017;
  parameter SI.RotationalSpringConstant k_ttx = 800e3;
  parameter SI.Inertia J_ttx = 0.003;
  parameter SI.Inertia J_slip = 0.006;
  parameter SI.Torque T_slip = 300 "slip clutch setting: 1.2 x the DUT's peak torque (AD-03)";
  parameter SI.Inertia J_adpt = 0.0029 "aluminium RA-L adapter";
  parameter Real zeta = 0.02;
  // DUT (RA-L)
  parameter SI.RotationalSpringConstant k_gear = 53.3e3 "RA-L gearbox at small amplitude (calibrated to RUN-05)";
  parameter SI.Inertia J_rotor = 0.00045;
  parameter Real N = 15;
  parameter SI.Torque T_dut_max = 250 "DUT peak output torque (for braking in an e-stop)";
  // test: speed set point and the DUT's torque profile (continuous level, one peak pulse each way)
  parameter SI.AngularVelocity w_set = 20;
  parameter SI.Time t_ramp = 0.3 "speed ramp time";
  parameter SI.Torque T_cont = 0 "DUT continuous torque (positive drives in the positive direction)";
  parameter SI.Torque T_peak = 0 "DUT peak torque, 100 ms pulses of both signs";
  parameter SI.Torque T_ripple = 0 "DUT output torque ripple amplitude";
  parameter Real ripple_order = 2 "ripple cycles per output revolution";
  parameter Real T_slew = 2e4 "DUT torque slew rate, Nm/s (400 Nm in 20 ms)";
  // safety: e-stop (category 1) and DUT output jam
  parameter SI.Time t_estop = 100 "e-stop pressed";
  parameter SI.Time t_jam = 100 "DUT output flange seizes";
  parameter SI.Time t_react = 0.02 "safety PLC plus drive reaction";
  parameter Real dut_brakes = 1 "1: the DUT drive also brakes in an e-stop; 0: the DUT is switched off (STO) at once";
  parameter SI.AngularVelocity w_stopped = 0.2 "standstill threshold";

  // outputs for Launch
  output SI.AngularVelocity w_dut = dutFlange.w "DUT flange speed";
  output SI.Torque tau_ttx = ttx.tau "torque flange";
  output SI.Torque tau_cpl = cpl1.tau "load-side coupling";
  output SI.Torque tau_load = loadMotor.tau "load machine torque";
  output Real speed_err_pct = if time > t_ramp + 0.2 and abs(w_set) > 0 then 100 * abs(dutFlange.w - w_set) / abs(w_set) else 0;
  output SI.Torque flange_abs = abs(ttx.tau) "flange torque magnitude";
  output Real load_util_pct = 100 * abs(torqueLimit.u) / T_load_max "load torque demanded, % of the machine's peak (over 100 % = saturated)";
  output SI.AngularVelocity w_abs = abs(dutFlange.w);
  output Real slip_deg = abs(clutch.phi_rel) * 180 / pi "slip clutch slip";
  discrete output SI.Time t_stop(start = 0, fixed = true) "time from e-stop to both sides at standstill";
  Boolean stoppedOnce(start = false, fixed = true);
  parameter Real k_brake = 100 "DUT braking: torque per rad/s, saturated at T_dut_max (a speed loop to zero)";
  Boolean estop = time >= t_estop + t_react;
  Boolean tripped = time >= t_jam + t_react;
  Boolean sto(start = false, fixed = true) "safe torque off on the load drive, latched";

  // load side
  Rotational.Components.Inertia load(J = J_load + J_cpl / 2, phi(start = 0, fixed = true), w(start = 0, fixed = true));
  Rotational.Sources.Torque loadMotor;
  Rotational.Components.BearingFriction drag(tau_pos = [0, T_fric; 100, T_fric], peak = 1);
  Rotational.Components.Fixed ground;
  Rotational.Sensors.SpeedSensor loadSpeed;
  Blocks.Continuous.LimPID speedPI(controllerType = Modelica.Blocks.Types.SimpleController.PI, k = kp_w, Ti = Ti_w, yMax = T_load_max, yMin = -T_load_max,
    initType = Modelica.Blocks.Types.Init.InitialState, withFeedForward = false);
  Blocks.Continuous.FirstOrder currentLoop(T = tau_i, initType = Modelica.Blocks.Types.Init.InitialState);
  Blocks.Continuous.FirstOrder ffFilter(T = tau_ff, initType = Modelica.Blocks.Types.Init.InitialState);
  Blocks.Nonlinear.Limiter torqueLimit(uMax = T_load_max);
  // shaft line
  Rotational.Components.SpringDamper cpl1(c = k_cpl, d = 2 * zeta * k_cpl / (2 * pi * 400));
  Rotational.Components.Inertia hub1(J = J_cpl / 2 + J_shaft / 2);
  Rotational.Components.SpringDamper shaft(c = k_shaft, d = 2 * zeta * k_shaft / (2 * pi * 400));
  Rotational.Components.Inertia hub2(J = J_shaft / 2 + J_cpl / 2);
  Rotational.Components.SpringDamper cpl2(c = k_cpl, d = 2 * zeta * k_cpl / (2 * pi * 400));
  Rotational.Components.Inertia ttxIn(J = J_cpl / 2 + J_ttx / 2);
  Rotational.Components.SpringDamper ttx(c = k_ttx, d = 2 * zeta * k_ttx / (2 * pi * 400));
  Rotational.Components.Inertia clutchIn(J = J_ttx / 2 + J_slip / 2);
  Rotational.Components.Clutch clutch(mu_pos = [0, 1], peak = 1.1, cgeo = 1, fn_max = T_slip) "slips at T_slip, breaks away at 1.1 T_slip";
  Blocks.Sources.Constant clamp(k = 1);
  Rotational.Components.Inertia dutFlange(J = J_slip / 2 + J_adpt);
  // DUT
  Rotational.Components.SpringDamper gear(c = k_gear, d = 2 * zeta * k_gear / (2 * pi * 400));
  Rotational.Components.Inertia rotor(J = J_rotor * N ^ 2);
  Rotational.Sources.Torque dutMotor;
  Rotational.Sources.Torque jam "seized output flange: a very stiff lock to the housing from t_jam";
  parameter SI.RotationalSpringConstant k_jam = 5e6 "stiffness of the seized gear stage";
  discrete SI.Angle phi_jam(start = 0, fixed = true);
  SI.AngularVelocity w_ref "speed set point";
  SI.Torque T_dut_cmd "DUT torque profile before the safety functions";
  Blocks.Nonlinear.SlewRateLimiter slew(Rising = T_slew, Falling = -T_slew, initType = Modelica.Blocks.Types.Init.InitialState);
equation
  // speed set point: ramp, then hold; in an e-stop the drive brakes at its limit (category 1)
  w_ref = if estop then 0 else w_set * min(1, time / t_ramp);
  speedPI.u_s = w_ref;
  connect(loadSpeed.flange, load.flange_a);
  connect(loadSpeed.w, speedPI.u_m);
  ffFilter.u = ttx.tau;
  torqueLimit.u = speedPI.y - k_ff * ffFilter.y;
  connect(torqueLimit.y, currentLoop.u);
  // STO: no torque once stopped after an e-stop, and at once when the safety PLC trips on a jam
  when {tripped, estop and abs(load.w) < w_stopped} then
    sto = true;
  end when;
  loadMotor.tau = if sto then 0 else currentLoop.y;
  connect(loadMotor.flange, load.flange_a);
  connect(drag.flange_a, load.flange_a);
  connect(drag.support, ground.flange);
  // DUT torque profile: continuous level, +peak pulse, reverse, -peak pulse
  T_dut_cmd = if time < 0.5 then 0 else if time < 1.0 then T_cont else if time < 1.1 then T_peak
    else if time < 1.5 then T_cont else if time < 2.0 then -T_cont else if time < 2.1 then -T_peak else if time < 2.5 then -T_cont else 0;
  // output-side torque: the rotor inertia is already referred to the output through N^2
  // the DUT drive brakes on its own motor encoder (rotor speed); braking on the output flange through the
  // compliant gearbox is non-collocated and limit-cycles
  dutMotor.tau = if estop then dut_brakes * max(-T_dut_max, min(T_dut_max, -k_brake * rotor.w))
                 else if tripped then 0 else slew.y + T_ripple * sin(ripple_order * dutFlange.phi);
  slew.u = T_dut_cmd;
  when time >= t_jam then
    phi_jam = dutFlange.phi;
  end when;
  jam.tau = if time >= t_jam then -k_jam * (dutFlange.phi - phi_jam) - 2 * 0.2 * sqrt(k_jam * dutFlange.J) * dutFlange.w else 0;
  connect(clamp.y, clutch.f_normalized);
  connect(load.flange_b, cpl1.flange_a);
  connect(cpl1.flange_b, hub1.flange_a);
  connect(hub1.flange_b, shaft.flange_a);
  connect(shaft.flange_b, hub2.flange_a);
  connect(hub2.flange_b, cpl2.flange_a);
  connect(cpl2.flange_b, ttxIn.flange_a);
  connect(ttxIn.flange_b, ttx.flange_a);
  connect(ttx.flange_b, clutchIn.flange_a);
  connect(clutchIn.flange_b, clutch.flange_a);
  connect(clutch.flange_b, dutFlange.flange_a);
  connect(dutFlange.flange_b, gear.flange_a);
  connect(gear.flange_b, rotor.flange_a);
  connect(dutMotor.flange, rotor.flange_b);
  connect(jam.flange, dutFlange.flange_b);
  when estop and abs(load.w) < w_stopped and abs(dutFlange.w) < w_stopped and abs(rotor.w) < w_stopped and not pre(stoppedOnce) then
    t_stop = time - t_estop;
    stoppedOnce = true;
  end when;
  annotation(experiment(StopTime = 3, Interval = 1e-4, Tolerance = 1e-7), uses(Modelica(version = "4.0.0")));
end DX500Drivetrain;
