within ;
model DX500Enclosure "DX-500 thermal enclosure: DUT ambient held at 40 degC while the DUT duty-cycles"
  import SI = Modelica.Units.SI;
  import Modelica.Thermal.HeatTransfer;
  import Modelica.Blocks;
  // plant (Launch binds these to quantities; see modelica_models in model.yaml)
  parameter SI.HeatCapacity C_air = 45000 "air, fixture and enclosure liner seen by the air";
  parameter SI.ThermalConductance G_wall = 6 "enclosure walls and leakage to the lab";
  parameter SI.HeatCapacity C_dut = 7000 "DUT housing";
  parameter SI.ThermalConductance G_dut = 8 "DUT housing to air and fixture";
  parameter SI.HeatFlowRate P_loss = 250 "DUT losses at continuous duty";
  parameter SI.HeatFlowRate Q_heat_max = 800 "heater capacity";
  parameter SI.HeatFlowRate Q_cool_max = 600 "chilled-water coil capacity";
  // conditions
  parameter Real T_set_degC = 40 "DUT ambient set point";
  parameter Real T_lab_degC = 20 "lab air, mean";
  parameter Real T_lab_swing = 2 "lab air swing, amplitude in K";
  parameter SI.Time t_duty = 3600 "DUT starts duty cycling";
  parameter SI.Time duty_period = 600 "DUT on/off period";
  // controller
  parameter Real k_p = 150 "PI gain, W/K";
  parameter SI.Time T_i = 300 "PI integral time";
  parameter SI.Time tau_sensor = 20 "air temperature probe time constant";

  HeatTransfer.Components.HeatCapacitor air(C = C_air, T(start = 273.15 + T_lab_degC, fixed = true));
  HeatTransfer.Components.HeatCapacitor dut(C = C_dut, T(start = 273.15 + T_lab_degC, fixed = true));
  HeatTransfer.Components.ThermalConductor wall(G = G_wall);
  HeatTransfer.Components.ThermalConductor dutToAir(G = G_dut);
  HeatTransfer.Sources.PrescribedTemperature lab;
  HeatTransfer.Sources.PrescribedHeatFlow dutLoss;
  HeatTransfer.Sources.PrescribedHeatFlow conditioner "heater (+) and chilled-water coil (-)";
  HeatTransfer.Sensors.TemperatureSensor probe;
  Blocks.Continuous.FirstOrder probeLag(T = tau_sensor, initType = Modelica.Blocks.Types.Init.InitialOutput, y_start = 273.15 + T_lab_degC);
  Blocks.Continuous.LimPID pi(controllerType = Modelica.Blocks.Types.SimpleController.PI, k = k_p, Ti = T_i, yMax = Q_heat_max, yMin = -Q_cool_max,
    initType = Modelica.Blocks.Types.Init.InitialState);
  Blocks.Sources.Constant setpoint(k = 273.15 + T_set_degC);
  Blocks.Sources.Sine labAir(amplitude = T_lab_swing, f = 1 / 7200, offset = 273.15 + T_lab_degC);
  Blocks.Sources.Pulse duty(amplitude = P_loss, period = duty_period, width = 50, startTime = t_duty);
  output Real T_air_degC = air.T - 273.15 "DUT ambient";
  output Real T_dut_degC = dut.T - 273.15 "DUT housing";
  output Real Q_conditioner = conditioner.Q_flow "conditioner heat flow, W";
equation
  connect(labAir.y, lab.T);
  connect(lab.port, wall.port_a);
  connect(wall.port_b, air.port);
  connect(duty.y, dutLoss.Q_flow);
  connect(dutLoss.port, dut.port);
  connect(dut.port, dutToAir.port_a);
  connect(dutToAir.port_b, air.port);
  connect(air.port, probe.port);
  connect(probe.T, probeLag.u);
  connect(setpoint.y, pi.u_s);
  connect(probeLag.y, pi.u_m);
  connect(pi.y, conditioner.Q_flow);
  connect(conditioner.port, air.port);
  annotation(experiment(StopTime = 10800, Interval = 5));
end DX500Enclosure;
