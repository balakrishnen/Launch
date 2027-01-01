within ;
model DX500BusDischarge "DX-500 lockout: the load drive's DC link and the DUT 48 V supply discharge through their bleeders after isolation"
  import SI = Modelica.Units.SI;
  import Modelica.Electrical.Analog;
  // load drive DC link (P-LDRV), isolated from the building DC bus by the LOTO disconnect
  parameter SI.Voltage V_bus = 650 "DC link voltage at isolation (building DC bus nominal)";
  parameter SI.Capacitance C_bus = 3.3e-3 "drive DC link capacitance";
  parameter SI.Resistance R_bleed = 4700 "bleeder switched across the link by the LOTO auxiliary contact";
  parameter SI.Resistance R_internal = 1e6 "drive's own discharge path (large: not relied on)";
  // DUT supply output (P-DUTPS)
  parameter SI.Voltage V_dut = 60 "DUT supply at its maximum setting";
  parameter SI.Capacitance C_dut = 0.02 "DUT supply output plus the DUT's own bus capacitance";
  parameter SI.Resistance R_dut = 100 "DUT supply output bleeder";
  parameter SI.Time t_loto = 1 "isolation";
  parameter SI.Voltage V_safe = 60 "touch-safe residual voltage (IEC 60204-1, 6.2.4)";
  output SI.Voltage v_bus = busCap.v;
  output SI.Voltage v_dutbus = dutCap.v;
  output SI.Power p_bleed = bleeder.LossPower "power in the bleeder";
  output SI.Energy e_bus = 0.5 * C_bus * busCap.v ^ 2;
  discrete output SI.Time discharge_s(start = 0, fixed = true) "isolation to both buses below V_safe";
  Boolean safe(start = false, fixed = true);

  Analog.Basic.Capacitor busCap(C = C_bus, v(start = V_bus, fixed = true));
  Analog.Basic.Resistor bleeder(R = R_bleed);
  Analog.Basic.Resistor internal(R = R_internal);
  Analog.Ideal.IdealClosingSwitch lotoContact;
  Analog.Basic.Ground g1;
  Analog.Basic.Capacitor dutCap(C = C_dut, v(start = V_dut, fixed = true));
  Analog.Basic.Resistor dutBleeder(R = R_dut);
  Analog.Basic.Ground g2;
equation
  lotoContact.control = time >= t_loto;
  connect(busCap.p, lotoContact.p);
  connect(lotoContact.n, bleeder.p);
  connect(bleeder.n, busCap.n);
  connect(internal.p, busCap.p);
  connect(internal.n, busCap.n);
  connect(busCap.n, g1.p);
  connect(dutCap.p, dutBleeder.p);
  connect(dutBleeder.n, dutCap.n);
  connect(dutCap.n, g2.p);
  when time > t_loto and busCap.v < V_safe and dutCap.v < V_safe and not pre(safe) then
    discharge_s = time - t_loto;
    safe = true;
  end when;
  annotation(experiment(StopTime = 120, Interval = 0.05), uses(Modelica(version = "4.0.0")));
end DX500BusDischarge;
