package DX_500_Structure {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;

    // Items carried across interfaces
    item def Item_12_M10_on_101_5_mm { doc /* 12×M10 on 101.5 mm */ }
    item def Item_3_balls_in_vees { doc /* 3 balls in vees */ }
    item def Item_48_V { doc /* 48 V */ }
    item def Item_8_M3_on_48_mm_RA_M { doc /* 8×M3 on 48 mm (RA-M) */ }
    item def Item_8_M4_on_62_mm_RA_L { doc /* 8×M4 on 62 mm (RA-L) */ }
    item def Coded_power { doc /* Coded power */ }
    item def Coolant_loop { doc /* Coolant loop */ }
    item def Datum_pins { doc /* Datum pins */ }
    item def Dowelled_flange { doc /* Dowelled flange */ }
    item def Dowels { doc /* Dowels */ }
    item def Dowels_after_alignment { doc /* Dowels after alignment */ }
    item def EtherCAT { doc /* EtherCAT */ }
    item def Frequency_output_60_kHz_20_kHz { doc /* Frequency output 60 kHz ±20 kHz */ }
    item def Guard_lock { doc /* Guard lock */ }
    item def Jack_screws { doc /* Jack screws */ }
    item def Module_ID_to_safety_PLC { doc /* Module ID to safety PLC */ }
    item def Pilot { doc /* Pilot */ }
    item def Pilot_75_h6 { doc /* Pilot Ø75 h6 */ }
    item def Preload { doc /* Preload */ }
    item def Regen_DC { doc /* Regen DC */ }
    item def STO { doc /* STO */ }
    item def STO_A { doc /* STO_A */ }
    item def STO_B { doc /* STO_B */ }
    item def Safe_speed { doc /* Safe speed */ }
    item def Sensor_bus { doc /* Sensor bus */ }
    item def Shims { doc /* Shims */ }
    item def Shrink_disc { doc /* Shrink disc */ }
    item def Slip_clutch_2 { doc /* Slip clutch */ }
    item def Speed_angle { doc /* Speed/angle */ }
    item def T_slot_clamps { doc /* T-slot clamps */ }

    // Port definitions, one per interface (both ends carry the same items)
    port def <'IF-01'> IF_01_Port { doc /* Load motor → coupling 1 [mechanical torque] */ inout item shrink_disc : Shrink_disc; inout item pilot : Pilot; }
    port def <'IF-02'> IF_02_Port { doc /* Coupling 2 → torque flange [mechanical torque] */ inout item _12_m10_on_101_5_mm : Item_12_M10_on_101_5_mm; inout item pilot_75_h6 : Pilot_75_h6; }
    port def <'IF-03'> IF_03_Port { doc /* Shaft line → DUT adapter [mechanical torque] */ inout item dowelled_flange : Dowelled_flange; inout item slip_clutch : Slip_clutch_2; }
    port def <'IF-04'> IF_04_Port { doc /* Adapter → actuator output flange [mechanical torque] */ inout item _8_m4_on_62_mm_ra_l : Item_8_M4_on_62_mm_RA_L; inout item _8_m3_on_48_mm_ra_m : Item_8_M3_on_48_mm_RA_M; inout item dowels : Dowels; }
    port def <'IF-05'> IF_05_Port { doc /* Kinematic mount → bedplate [mechanical datum] */ inout item t_slot_clamps : T_slot_clamps; inout item _3_balls_in_vees : Item_3_balls_in_vees; inout item preload : Preload; }
    port def <'IF-06'> IF_06_Port { doc /* Pedestal and load motor → bedplate [mechanical datum] */ inout item shims : Shims; inout item jack_screws : Jack_screws; inout item dowels_after_alignment : Dowels_after_alignment; }
    port def <'IF-07'> IF_07_Port { doc /* Cell ↔ DUT power and EtherCAT [electrical power + data + safety] */ inout item ethercat : EtherCAT; inout item _48_v : Item_48_V; inout item sto_a : STO_A; inout item sto_b : STO_B; }
    port def <'IF-08'> IF_08_Port { doc /* Safety PLC ↔ load drive and DUT [safety] */ inout item sto : STO; inout item safe_speed : Safe_speed; inout item guard_lock : Guard_lock; }
    port def <'IF-09'> IF_09_Port { doc /* Torque flange → DAQ [electrical signal] */ inout item frequency_output_60_khz_20_khz : Frequency_output_60_kHz_20_kHz; inout item speed_angle : Speed_angle; }
    port def <'IF-11'> IF_11_Port { doc /* Linear module sub-plate → bedplate datums [mechanical datum] */ inout item t_slot_clamps : T_slot_clamps; inout item datum_pins : Datum_pins; }
    port def <'IF-12'> IF_12_Port { doc /* Modules → connector panel [electrical + safety] */ inout item coded_power : Coded_power; inout item ethercat : EtherCAT; inout item sensor_bus : Sensor_bus; inout item module_id_to_safety_plc : Module_ID_to_safety_PLC; }
    port def <'IF-10'> IF_10_Port { doc /* Load drive → building DC bus [power + thermal] */ inout item regen_dc : Regen_DC; inout item coolant_loop : Coolant_loop; }

    // Part definitions
    part def Dynamometer_cell { doc /* system */ }
    part def Bedplate { doc /* mechanical */ }
    part def Isolation_mounts { doc /* mechanical */ }
    part def Load_motor { doc /* electrical */ }
    part def Load_drive { doc /* electrical */ }
    part def Shaft { doc /* mechanical */ }
    part def Disc_couplings { doc /* mechanical */ }
    part def Pedestal { doc /* mechanical */ }
    part def Torque_transducer { doc /* electrical */ }
    part def Low_range_transducer { doc /* electrical */ }
    part def Reference_encoder { doc /* electrical */ }
    part def Adapter_plates { doc /* mechanical */ }
    part def Kinematic_mount { doc /* mechanical */ }
    part def Output_lock { doc /* mechanical */ }
    part def Slip_clutch { doc /* mechanical */ }
    part def Thermal_enclosure { doc /* mechanical */ }
    part def Guarding { doc /* mechanical */ }
    part def Safety_PLC { doc /* electrical */ }
    part def Chiller { doc /* mechanical */ }
    part def Real_time_controller { doc /* electrical */ }
    part def DAQ { doc /* electrical */ }
    part def Power_analyser { doc /* electrical */ }
    part def DUT_supply { doc /* electrical */ }
    part def Linear_load_module { doc /* mechanical */ }
    part def Connector_panel { doc /* electrical */ }
    part def Test_software { doc /* software */ }
    part def DUT { doc /* system */ }

    // Quantities not owned by a part (material properties, shared constants)
    attribute <'Q-G-STEEL'> shear_modulus_of_4340_steel : PressureValue = 80 [GPa] { doc /* Shear modulus of 4340 steel; sourced; handbook */ }

    part <'P-DX'> dynamometer_cell : Dynamometer_cell {
        doc /* DX-500 actuator dynamometer cell */
        attribute changeover_min = 24 [min] { doc /* from RUN-10 measured in TST-10 on 2027-01-24 */ }
        attribute crit_speed_ratio = 7.8 { doc /* from SIM-01 (Ansys Mechanical (modal)) */ }
        attribute estop_ms = 240 [ms] { doc /* from RUN-09 measured in TST-12 on 2027-01-23 */ }
        attribute f_tors_hz = 361 [Hz] { doc /* from RUN-06 measured in TST-05 on 2027-01-21 */ }
        attribute grr_pct = 7.91693 { doc /* from MSA-01 gauge R&R (ANOVA) */ }
        attribute load_peak_nm = 612 [N*m] { doc /* from RUN-01 measured in TST-01 on 2027-01-18 */ }
        attribute low_torque_noise_nm = 0.1 [N*m] { doc /* from RUN-04 measured in TST-04 on 2027-01-19 */ }
        attribute misalign_mm = 0.03 [mm] { doc /* from RUN-07 measured in TST-06 on 2027-01-17 */ }
        attribute sf_fatigue = 2.6 { doc /* from SIM-03 (Hand calculation + FEA) */ }
        attribute skew_us = 4 [us] { doc /* from RUN-08 measured in TST-09 on 2027-01-22 */ }
        attribute speed_rad_s = 41.5 [rad/s] { doc /* from RUN-02 measured in TST-02 on 2027-01-18 */ }
        attribute t_dev_c = 0.7 [K] { doc /* from RUN-11 measured in TST-08 on 2027-01-24 */ }
        attribute torque_err_nm = 0.31 [N*m] { doc /* from RUN-03 measured in TST-03 on 2027-01-19 */ }
        part <'P-BASE'> bedplate : Bedplate {
            doc /* Cast-iron T-slot bedplate 2000 × 800 × 200 mm */
            port if_05 : IF_05_Port;
            port if_06 : IF_06_Port;
            port if_11 : IF_11_Port;
        }
        part <'P-ISO'> isolation_mounts : Isolation_mounts {
            doc /* Air-spring isolation mounts (4), 3 Hz */
        }
        part <'P-LOAD'> load_motor : Load_motor {
            doc /* Load machine: direct-drive torque motor 600 Nm peak, 400 Nm cont., 500 rpm, water-cooled */
            attribute <'Q-J-LOAD'> load_motor_rotor_inertia : MomentOfInertiaValue = 0.18 [kg*m^2] { doc /* Load motor rotor inertia; sourced; torque motor catalog, 600 Nm frame */ }
            port if_01 : IF_01_Port;
        }
        part <'P-LDRV'> load_drive : Load_drive {
            doc /* Regenerative load drive, 4-quadrant, DC-bus return */
            port if_08 : IF_08_Port;
            port if_10 : IF_10_Port;
        }
        part <'P-SHAFT'> shaft : Shaft {
            doc /* Intermediate shaft (4340, Ø60 mm, short) with machined flange faces */
            attribute <'Q-D-SHAFT'> intermediate_shaft_diameter : LengthValue = 60 [mm] { doc /* Intermediate shaft diameter; sourced; P-SHAFT drawing */ }
            attribute <'Q-L-SHAFT'> intermediate_shaft_free_length_between_t : LengthValue = 170 [mm] { doc /* Intermediate shaft free length between the coupling hubs; sourced; P-SHAFT drawing */ }
            attribute <'Q-K-SHAFT'> intermediate_shaft_torsional_stiffness : TorqueValue = 600000 [N*m/rad] { doc /* Intermediate shaft torsional stiffness; assumed */ }
            port if_03 : IF_03_Port;
        }
        part <'P-CPL'> disc_couplings : Disc_couplings {
            doc /* Disc-pack couplings (2), torsionally stiff, 800 Nm */
            attribute <'Q-J-CPL'> disc_pack_coupling_inertia_each : MomentOfInertiaValue = 0.004 [kg*m^2] { doc /* Disc-pack coupling inertia, each; sourced; coupling catalog, 800 Nm size */ }
            attribute <'Q-K-CPL'> disc_pack_coupling_torsional_stiffness_e : TorqueValue = 140000 [N*m/rad] { doc /* Disc-pack coupling torsional stiffness, each; sourced; coupling catalog at rated torque (FD-01 says lower at chirp amplitudes) */ }
            port if_01 : IF_01_Port;
            port if_02 : IF_02_Port;
        }
        part <'P-PED'> pedestal : Pedestal {
            doc /* Bearing pedestal with preloaded angular-contact pair */
            port if_06 : IF_06_Port;
        }
        part <'P-TTX'> torque_transducer : Torque_transducer {
            doc /* Inline torque flange 500 Nm, 0.05 % class, speed/angle output */
            attribute <'Q-K-TTX'> torque_flange_torsional_stiffness : TorqueValue = 800000 [N*m/rad] { doc /* Torque flange torsional stiffness; assumed; design paper assumption, to be confirmed on the flange datasheet */ }
            attribute <'Q-J-TTX'> torque_flange_rotor_inertia : MomentOfInertiaValue = 0.003 [kg*m^2] { doc /* Torque flange rotor inertia; assumed; estimated from flange mass */ }
            port if_02 : IF_02_Port;
            port if_09 : IF_09_Port;
        }
        part <'P-TTL'> low_range_transducer : Low_range_transducer {
            doc /* Low-range torque transducer 10 Nm (back-drive module, swaps in) */
        }
        part <'P-RENC'> reference_encoder : Reference_encoder {
            doc /* Reference encoder 23-bit on the DUT side */
        }
        part <'P-ADPT'> adapter_plates : Adapter_plates {
            doc /* DUT adapter plates (RA-S, RA-M, RA-L) with dowelled flanges */
            attribute <'Q-J-ADPT'> ra_l_adapter_plate_and_dut_output_flange : MomentOfInertiaValue = 0.008 [kg*m^2] { doc /* RA-L adapter plate and DUT output flange inertia; assumed; CAD mass properties of the RA-L adapter, estimated */ }
            port if_03 : IF_03_Port;
            port if_04 : IF_04_Port;
        }
        part <'P-KIN'> kinematic_mount : Kinematic_mount {
            doc /* Kinematic quick-change mount (3-ball/vee, clamped) on an angle plate */
            port if_05 : IF_05_Port;
        }
        part <'P-LOCK'> output_lock : Output_lock {
            doc /* Output lock and torque-reaction arm for locked-output tests */
        }
        part <'P-SLIP'> slip_clutch : Slip_clutch {
            doc /* Torque-limiting slip clutch set at 1.2× DUT peak (per adapter) */
            attribute <'Q-T-SLIP'> slip_clutch_setting_for_the_ra_l : TorqueValue = 300 [N*m] { doc /* Slip clutch setting for the RA-L; assumed; AD-03 (1.2 x DUT peak) */ }
            attribute <'Q-J-SLIP'> slip_clutch_inertia : MomentOfInertiaValue = 0.006 [kg*m^2] { doc /* Slip clutch inertia; assumed; estimated from clutch mass */ }
        }
        part <'P-THERM'> thermal_enclosure : Thermal_enclosure {
            doc /* Thermal enclosure around the DUT, -10 to 60 °C, low-velocity air */
            attribute <'Q-C-ENCL'> heat_capacity_seen_by_the_enclosure_air : HeatCapacityValue = 45000 [J/K] { doc /* Heat capacity seen by the enclosure air (air, fixture, liner); assumed */ }
            attribute <'Q-G-ENCL'> enclosure_wall_and_leakage_conductance_t : ThermalConductanceValue = 6 [W/K] { doc /* Enclosure wall and leakage conductance to the lab; assumed */ }
            attribute <'Q-Q-HEAT'> enclosure_heater_capacity : PowerValue = 800 [W] { doc /* Enclosure heater capacity; assumed */ }
        }
        part <'P-GUARD'> guarding : Guarding {
            doc /* Containment guarding: 6 mm steel lower shell, 12 mm polycarbonate doors, guard locking */
            attribute <'Q-M-FRAG'> containment_design_fragment_mass : MassValue = 100 [g] { doc /* Containment design fragment mass; assumed; containment basis */ }
            attribute <'Q-V-FRAG'> containment_design_fragment_speed : SpeedValue = 50 [m/s] { doc /* Containment design fragment speed; assumed; containment basis */ }
            attribute <'Q-E-FRAG'> containment_design_energy : EnergyValue = 250 [J] { doc /* Containment design energy; assumed; R-12 containment basis */ }
        }
        part <'P-SPLC'> safety_plc : Safety_PLC {
            doc /* Safety PLC, door switches with guard locking, e-stops, safe speed monitor */
            port if_08 : IF_08_Port;
        }
        part <'P-CHILL'> chiller : Chiller {
            doc /* Chiller for load motor and enclosure, 8 kW */
            attribute <'Q-Q-COOL'> enclosure_chilled_water_coil_capacity : PowerValue = 600 [W] { doc /* Enclosure chilled-water coil capacity; assumed */ }
            port if_10 : IF_10_Port;
        }
        part <'P-RTC'> real_time_controller : Real_time_controller {
            doc /* Real-time controller, EtherCAT master for load drive and DUT, 10 kHz */
            port if_07 : IF_07_Port;
            port if_12 : IF_12_Port;
        }
        part <'P-DAQ'> daq : DAQ {
            doc /* DAQ: strain, thermocouples, analog, all on the controller's clock */
            port if_09 : IF_09_Port;
        }
        part <'P-PA'> power_analyser : Power_analyser {
            doc /* Power analyser, 4 channels, 0.05 % basic accuracy */
        }
        part <'P-DUTPS'> dut_supply : DUT_supply {
            doc /* Bidirectional DUT supply 0-60 V, ±100 A */
            attribute <'Q-V-DUT'> dut_supply_voltage : ElectricPotentialValue = 48 [V] { doc /* DUT supply voltage; sourced; R-20 */ }
            attribute <'Q-I-DUT'> dut_supply_current : ElectricCurrentValue = 100 [A] { doc /* DUT supply current; sourced; R-20 */ }
        }
        part <'P-LINMOD'> linear_load_module : Linear_load_module {
            doc /* Linear load module: ball-screw load actuator 10 kN, 250 mm/s, inline load cell, linear encoder, on its own sub-plate */
            port if_11 : IF_11_Port;
        }
        part <'P-PANEL'> connector_panel : Connector_panel {
            doc /* Module connector panel (power, EtherCAT, sensors, safety) with coded connectors */
            port if_12 : IF_12_Port;
        }
        part <'P-SW'> test_software : Test_software {
            doc /* Test sequencer, limits, data pipeline to the test data system */
        }
        part <'P-DUT'> dut : DUT {
            doc /* Actuator under test (RA-S, RA-M, RA-L) */
            attribute <'Q-N-RAL'> ra_l_gear_reduction = 15 { doc /* RA-L gear reduction; sourced; RA-L actuator specification (reference design) */ }
            attribute <'Q-W-ROTOR'> ra_l_motor_rotor_speed_at_40_rad_s_outpu : FrequencyValue = 600 [rad/s] { doc /* RA-L motor rotor speed at 40 rad/s output; assumed */ }
            attribute <'Q-W-OUT'> highest_output_speed : FrequencyValue = 40 [rad/s] { doc /* Highest output speed; sourced; R-02 */ }
            attribute <'Q-E-ROTOR'> ra_l_rotor_stored_energy_at_full_speed : EnergyValue = 81 [J] { doc /* RA-L rotor stored energy at full speed; assumed; containment energy budget (design paper, section 8) */ }
            attribute <'Q-J-ROTOR'> ra_l_motor_rotor_inertia : MomentOfInertiaValue = 0.00045 [kg*m^2] { doc /* RA-L motor rotor inertia; assumed */ }
            attribute <'Q-J-DUT'> dut_side_inertia_at_the_shaft_line_flang : MomentOfInertiaValue = 0.10925 [kg*m^2] { doc /* DUT-side inertia at the shaft-line flange (adapter plus reflected rotor); assumed */ }
            attribute <'Q-T-PEAK-RAL'> ra_l_peak_output_torque : TorqueValue = 250 [N*m] { doc /* RA-L peak output torque; sourced; actuator family sizing basis */ }
            attribute <'Q-T-IMPACT-RAL'> ra_l_impact_test_torque : TorqueValue = 375 [N*m] { doc /* RA-L impact test torque; sourced; UC-05 impact and run-to-failure */ }
            attribute <'Q-K-GEAR'> ra_l_gearbox_torsional_stiffness_at_the : TorqueValue = 80000 [N*m/rad] { doc /* RA-L gearbox torsional stiffness at the output; assumed; typical for a strain-wave or planetary gearbox of this size; range 30 to 200 kNm/rad until the actuator team confirms */ }
            attribute <'Q-C-DUT-TH'> dut_housing_heat_capacity : HeatCapacityValue = 7000 [J/K] { doc /* DUT housing heat capacity; assumed */ }
            attribute <'Q-G-DUT-AIR'> dut_housing_to_air_and_fixture_conductan : ThermalConductanceValue = 8 [W/K] { doc /* DUT housing to air and fixture conductance (still air); assumed */ }
            attribute <'Q-P-DUT-LOSS'> dut_losses_at_continuous_duty : PowerValue = 250 [W] { doc /* DUT losses at continuous duty; assumed */ }
            port if_04 : IF_04_Port;
            port if_07 : IF_07_Port;
        }
        interface <'IF-01-C'> if_01_c connect load_motor.if_01 to disc_couplings.if_01;
        interface <'IF-02-C'> if_02_c connect disc_couplings.if_02 to torque_transducer.if_02;
        interface <'IF-03-C'> if_03_c connect shaft.if_03 to adapter_plates.if_03;
        interface <'IF-04-C'> if_04_c connect adapter_plates.if_04 to dut.if_04;
        interface <'IF-05-C'> if_05_c connect kinematic_mount.if_05 to bedplate.if_05;
        interface <'IF-06-C'> if_06_c connect pedestal.if_06 to bedplate.if_06;
        interface <'IF-07-C'> if_07_c connect real_time_controller.if_07 to dut.if_07;
        interface <'IF-08-C'> if_08_c connect safety_plc.if_08 to load_drive.if_08;
        interface <'IF-09-C'> if_09_c connect torque_transducer.if_09 to daq.if_09;
        interface <'IF-11-C'> if_11_c connect linear_load_module.if_11 to bedplate.if_11;
        interface <'IF-12-C'> if_12_c connect connector_panel.if_12 to real_time_controller.if_12;
        interface <'IF-10-C'> if_10_c connect load_drive.if_10 to chiller.if_10;
    }
}
