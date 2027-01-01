package DX_500_UseCases {
    private import DX_500_Structure::*;
    private import DX_500_Requirements::*;

    part def <'AC-TECH'> Lab_technician;
    part def <'AC-ENG'> Test_engineer;
    part def <'AC-DUT'> Actuator_under_test;
    part def <'AC-SEQ'> Test_sequencer_software;
    part def <'AC-EHS'> EHS_reviewer;
    use case def <'UC-01'> Characterise_an_actuator_torque_speed_efficiency_map {
        doc /* Characterise an actuator (torque-speed, efficiency map) */
        subject cell : Dynamometer_cell;
        actor test_engineer : Test_engineer;
        actor actuator_under_test : Actuator_under_test;
        actor test_sequencer_software : Test_sequencer_software;
    }
    use case def <'UC-02'> Measure_back_drive_torque {
        doc /* Measure back-drive torque */
        subject cell : Dynamometer_cell;
        actor test_engineer : Test_engineer;
        actor actuator_under_test : Actuator_under_test;
    }
    use case def <'UC-03'> Torque_bandwidth_chirp_with_output_locked {
        doc /* Torque-bandwidth chirp with output locked */
        subject cell : Dynamometer_cell;
        actor test_engineer : Test_engineer;
        actor actuator_under_test : Actuator_under_test;
    }
    use case def <'UC-04'> Unattended_durability_at_3_speed {
        doc /* Unattended durability at 3× speed */
        subject cell : Dynamometer_cell;
        actor test_sequencer_software : Test_sequencer_software;
        actor actuator_under_test : Actuator_under_test;
    }
    use case def <'UC-05'> Impact_torque_and_run_to_failure {
        doc /* Impact torque and run-to-failure */
        subject cell : Dynamometer_cell;
        actor test_engineer : Test_engineer;
        actor actuator_under_test : Actuator_under_test;
    }
    use case def <'UC-06'> Change_over_to_another_actuator_type {
        doc /* Change over to another actuator type */
        subject cell : Dynamometer_cell;
        actor lab_technician : Lab_technician;
    }
    use case def <'UC-07'> Service_and_re_align {
        doc /* Service and re-align */
        subject cell : Dynamometer_cell;
        actor lab_technician : Lab_technician;
    }
    use case def <'UC-08'> Thermal_step_at_40_C {
        doc /* Thermal step at 40 °C */
        subject cell : Dynamometer_cell;
        actor test_sequencer_software : Test_sequencer_software;
        actor actuator_under_test : Actuator_under_test;
    }
    use case def <'UC-09'> Test_a_linear_actuator_LA_S_LA_L {
        doc /* Test a linear actuator (LA-S, LA-L) */
        subject cell : Dynamometer_cell;
        actor test_engineer : Test_engineer;
        actor actuator_under_test : Actuator_under_test;
    }

    verification def <'TST-01'> Load_torque_capability {
        doc /* Locked DUT reaction arm; 600 Nm for 100 ms both directions | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_01; }
    }
    verification def <'TST-02'> Speed_range_and_ripple {
        doc /* 0-40 rad/s sweep with reference encoder | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_02; }
    }
    verification def <'TST-03'> Torque_accuracy {
        doc /* Calibration arm with traceable masses, 10 points up and down | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_03; }
    }
    verification def <'TST-04'> Low_torque_noise_and_resolution {
        doc /* Back-drive module; 60 s at zero and 0.5 Nm | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_04; }
    }
    verification def <'TST-05'> Shaft_line_modal_test {
        doc /* Impact hammer and chirp through the load motor; heaviest adapter | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_05; verify r_06; }
    }
    verification def <'TST-06'> Alignment {
        doc /* Laser shaft alignment after install and after changeover | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_07; }
    }
    verification def <'TST-07'> Efficiency_uncertainty {
        doc /* GUM budget plus back-to-back check with a reference motor | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_08; }
    }
    verification def <'TST-08'> Enclosure_temperature_and_air_speed {
        doc /* 9-point thermocouple grid and hot-wire anemometer | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_09; }
    }
    verification def <'TST-09'> Channel_synchronisation {
        doc /* Common step injected on all channels | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_10; verify r_20; }
    }
    verification def <'TST-10'> Changeover {
        doc /* Three technicians, RA-S to RA-L and back, with alignment check | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_11; }
    }
    verification def <'TST-11'> Containment_analysis_and_witness_plate_test {
        doc /* Fragment energy analysis; witness plate at the doors on a deliberate flange burst | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_12; }
    }
    verification def <'TST-12'> Interlocks_and_e_stop {
        doc /* Open each door in every state; e-stop timing | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_13; verify r_14; }
    }
    verification def <'TST-13'> Independent_limits {
        doc /* Force over-torque and over-speed with sequencer disabled | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_15; }
    }
    verification def <'TST-14'> LOTO_and_stored_energy {
        doc /* Procedure walk-through; DC bus discharge time | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_16; }
    }
    verification def <'TST-15'> Fatigue_analysis {
        doc /* Goodman on shaft, key, bolts at ±400 Nm | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_17; }
    }
    verification def <'TST-16'> Availability_over_a_quarter {
        doc /* Log of scheduled vs available hours | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_18; }
    }
    verification def <'TST-17'> Gauge_R_R {
        doc /* 10 actuators × 3 operators × 3 repeats, peak and back-drive torque | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_19; }
    }
    verification def <'TST-18'> Heat_into_the_lab {
        doc /* Chiller and room energy balance at full load | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_21; }
    }
    verification def <'TST-19'> Installed_cost {
        doc /* PO totals and install labour | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_22; }
    }
    verification def <'TST-20'> Linear_module_force_and_speed {
        doc /* Reference load cell; LA-L at 10 kN push and pull | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_23; }
    }
    verification def <'TST-21'> Module_interface_audit {
        doc /* Swap each module; check datums, connectors and safety configuration | pass: meets requirement attribute | gate: Commissioning */
        objective { verify r_24; }
    }
}
