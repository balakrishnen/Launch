package DX_500_Behavior {
    private import DX_500_Structure::*;

    action def <'F-01'> Apply_and_absorb_load_torque { doc /* realizes R-01, R-02, R-21 */ }
    action def <'F-02'> Transmit_torque_between_load_and_DUT { doc /* realizes R-05, R-06, R-07, R-17 */ }
    action def <'F-03'> Measure_torque_high_range { doc /* realizes R-03, R-19 */ }
    action def <'F-04'> Measure_low_torque_back_drive { doc /* realizes R-04, R-19 */ }
    action def <'F-05'> Measure_speed_and_angle { doc /* realizes R-02, R-08 */ }
    action def <'F-06'> Hold_and_locate_the_DUT { doc /* realizes R-07, R-11 */ }
    action def <'F-07'> React_locked_output_torque { doc /* realizes R-01, R-05 */ }
    action def <'F-08'> Control_ambient_around_the_DUT { doc /* realizes R-09 */ }
    action def <'F-09'> Power_and_command_the_DUT { doc /* realizes R-20 */ }
    action def <'F-10'> Acquire_synchronised_data { doc /* realizes R-08, R-10 */ }
    action def <'F-11'> Sequence_tests_within_the_operating_envelope { doc /* realizes R-10, R-18 */ }
    action def <'F-12'> Contain_a_failed_test_article { doc /* realizes R-12 */ }
    action def <'F-13'> Keep_people_away_from_energised_motion { doc /* realizes R-13, R-14, R-16 */ }
    action def <'F-14'> Limit_torque_and_speed_independently_of_software { doc /* realizes R-15 */ }
    action def <'F-15'> Remove_heat_from_the_load_machine { doc /* realizes R-21, R-18 */ }
    action def <'F-17'> Apply_and_measure_linear_load { doc /* realizes R-23 */ }
    action def <'F-18'> Accept_and_locate_modules_on_common_datums { doc /* realizes R-24, R-11 */ }
    action def <'F-16'> Isolate_vibration_and_carry_the_load_path { doc /* realizes R-05, R-07 */ }

    action def <'SC-01'> Characterise_arm_torque_speed_sweep_efficiency_map_report {
        doc /* Characterise: arm, torque-speed sweep, efficiency map, report (use case UC-01) */
        first start;
        then action step1 : Keep_people_away_from_energised_motion;
        then action step2 : Power_and_command_the_DUT;
        then action step3 : Apply_and_absorb_load_torque;
        then action step4 : Transmit_torque_between_load_and_DUT;
        then action step5 : Measure_torque_high_range;
        then action step6 : Measure_speed_and_angle;
        then action step7 : Acquire_synchronised_data;
        then action step8 : Sequence_tests_within_the_operating_envelope;
        then done;
        action monitor1 : Remove_heat_from_the_load_machine;
    }
    action def <'SC-02'> Back_drive_fit_low_range_module_DUT_unpowered_slow_rotation {
        doc /* Back-drive: fit low-range module, DUT unpowered, slow rotation both ways (use case UC-02) */
        first start;
        then action step1 : Accept_and_locate_modules_on_common_datums;
        then action step2 : Limit_torque_and_speed_independently_of_software;
        then action step3 : Apply_and_absorb_load_torque;
        then action step4 : Measure_low_torque_back_drive;
        then action step5 : Acquire_synchronised_data;
        then done;
    }
    action def <'SC-03'> Bandwidth_lock_output_chirp_1_200_Hz_on_DUT_torque_command {
        doc /* Bandwidth: lock output, chirp 1-200 Hz on DUT torque command (use case UC-03) */
        first start;
        then action step1 : React_locked_output_torque;
        then action step2 : Power_and_command_the_DUT;
        then action step3 : Measure_torque_high_range;
        then action step4 : Acquire_synchronised_data;
        then done;
    }
    action def <'SC-04'> Durability_overnight_loop_duty_profile_limits_auto_stop {
        doc /* Durability overnight: loop duty profile, limits, auto-stop (use case UC-04) */
        first start;
        then action step1 : Sequence_tests_within_the_operating_envelope;
        then action step2 : Apply_and_absorb_load_torque;
        then action step3 : Power_and_command_the_DUT;
        then action step4 : Acquire_synchronised_data;
        then action step5 : Limit_torque_and_speed_independently_of_software;
        then done;
        action monitor1 : Remove_heat_from_the_load_machine;
        action monitor2 : Control_ambient_around_the_DUT;
    }
    action def <'SC-05'> Impact_and_run_to_failure_inside_containment {
        doc /* Impact and run-to-failure inside containment (use case UC-05) */
        first start;
        then action step1 : Keep_people_away_from_energised_motion;
        then action step2 : Limit_torque_and_speed_independently_of_software;
        then action step3 : Apply_and_absorb_load_torque;
        then action step4 : Measure_torque_high_range;
        then action step5 : Contain_a_failed_test_article;
        then done;
    }
    action def <'SC-06'> Changeover_safe_standstill_swap_adapter_on_kinematic_mount_l {
        doc /* Changeover: safe standstill, swap adapter on kinematic mount, load limits, alignment check (use case UC-06) */
        first start;
        then action step1 : Keep_people_away_from_energised_motion;
        then action step2 : Hold_and_locate_the_DUT;
        then action step3 : Accept_and_locate_modules_on_common_datums;
        then action step4 : Limit_torque_and_speed_independently_of_software;
        then action step5 : Transmit_torque_between_load_and_DUT;
        then done;
    }
    action def <'SC-07'> Service_LOTO_replace_coupling_discs_re_align_re_validate {
        doc /* Service: LOTO, replace coupling discs, re-align, re-validate (use case UC-07) */
        first start;
        then action step1 : Keep_people_away_from_energised_motion;
        then action step2 : Transmit_torque_between_load_and_DUT;
        then action step3 : Isolate_vibration_and_carry_the_load_path;
        then done;
    }
    action def <'SC-08'> Thermal_step_at_40_C {
        doc /* Thermal step at 40 °C (use case UC-08) */
        first start;
        then action step1 : Control_ambient_around_the_DUT;
        then action step2 : Power_and_command_the_DUT;
        then action step3 : Apply_and_absorb_load_torque;
        then action step4 : Acquire_synchronised_data;
        then done;
    }
    action def <'SC-09'> Linear_actuator_fit_linear_module_push_pull_force_speed_swee {
        doc /* Linear actuator: fit linear module, push/pull force-speed sweep (use case UC-09) */
        first start;
        then action step1 : Accept_and_locate_modules_on_common_datums;
        then action step2 : Limit_torque_and_speed_independently_of_software;
        then action step3 : Apply_and_measure_linear_load;
        then action step4 : Power_and_command_the_DUT;
        then action step5 : Acquire_synchronised_data;
        then done;
    }

    item def Accept_and_locate_modules_on_common_datums_Start;
    item def Acquire_synchronised_data_Start;
    item def Apply_and_absorb_load_torque_Start;
    item def Apply_and_measure_linear_load_Start;
    item def Contain_a_failed_test_article_Start;
    item def Hold_and_locate_the_DUT_Start;
    item def Isolate_vibration_and_carry_the_load_path_Start;
    item def Limit_torque_and_speed_independently_of_software_Start;
    item def Measure_low_torque_back_drive_Start;
    item def Measure_speed_and_angle_Start;
    item def Measure_torque_high_range_Start;
    item def Power_and_command_the_DUT_Start;
    item def Sequence_tests_within_the_operating_envelope_Start;
    item def Transmit_torque_between_load_and_DUT_Start;
    occurrence def <'SC-01-SEQ'> Characterise_arm_torque_speed_sweep_efficiency_m_Sequence {
        doc /* Characterise: arm, torque-speed sweep, efficiency map, report: who does each step, in order */
        ref part guarding : Guarding;
        ref part dut_supply : DUT_supply;
        ref part load_motor : Load_motor;
        ref part shaft : Shaft;
        ref part torque_transducer : Torque_transducer;
        ref part reference_encoder : Reference_encoder;
        ref part daq : DAQ;
        ref part test_software : Test_software;
        message step2 of Power_and_command_the_DUT_Start from guarding to dut_supply;
        message step3 of Apply_and_absorb_load_torque_Start from dut_supply to load_motor;
        message step4 of Transmit_torque_between_load_and_DUT_Start from load_motor to shaft;
        message step5 of Measure_torque_high_range_Start from shaft to torque_transducer;
        message step6 of Measure_speed_and_angle_Start from torque_transducer to reference_encoder;
        message step7 of Acquire_synchronised_data_Start from reference_encoder to daq;
        message step8 of Sequence_tests_within_the_operating_envelope_Start from daq to test_software;
    }
    occurrence def <'SC-02-SEQ'> Back_drive_fit_low_range_module_DUT_unpowered_sl_Sequence {
        doc /* Back-drive: fit low-range module, DUT unpowered, slow rotation both ways: who does each step, in order */
        ref part bedplate : Bedplate;
        ref part safety_plc : Safety_PLC;
        ref part load_motor : Load_motor;
        ref part low_range_transducer : Low_range_transducer;
        ref part daq : DAQ;
        message step2 of Limit_torque_and_speed_independently_of_software_Start from bedplate to safety_plc;
        message step3 of Apply_and_absorb_load_torque_Start from safety_plc to load_motor;
        message step4 of Measure_low_torque_back_drive_Start from load_motor to low_range_transducer;
        message step5 of Acquire_synchronised_data_Start from low_range_transducer to daq;
    }
    occurrence def <'SC-03-SEQ'> Bandwidth_lock_output_chirp_1_200_Hz_on_DUT_torq_Sequence {
        doc /* Bandwidth: lock output, chirp 1-200 Hz on DUT torque command: who does each step, in order */
        ref part output_lock : Output_lock;
        ref part dut_supply : DUT_supply;
        ref part torque_transducer : Torque_transducer;
        ref part daq : DAQ;
        message step2 of Power_and_command_the_DUT_Start from output_lock to dut_supply;
        message step3 of Measure_torque_high_range_Start from dut_supply to torque_transducer;
        message step4 of Acquire_synchronised_data_Start from torque_transducer to daq;
    }
    occurrence def <'SC-04-SEQ'> Durability_overnight_loop_duty_profile_limits_au_Sequence {
        doc /* Durability overnight: loop duty profile, limits, auto-stop: who does each step, in order */
        ref part test_software : Test_software;
        ref part load_motor : Load_motor;
        ref part dut_supply : DUT_supply;
        ref part daq : DAQ;
        ref part safety_plc : Safety_PLC;
        message step2 of Apply_and_absorb_load_torque_Start from test_software to load_motor;
        message step3 of Power_and_command_the_DUT_Start from load_motor to dut_supply;
        message step4 of Acquire_synchronised_data_Start from dut_supply to daq;
        message step5 of Limit_torque_and_speed_independently_of_software_Start from daq to safety_plc;
    }
    occurrence def <'SC-05-SEQ'> Impact_and_run_to_failure_inside_containment_Sequence {
        doc /* Impact and run-to-failure inside containment: who does each step, in order */
        ref part guarding : Guarding;
        ref part safety_plc : Safety_PLC;
        ref part load_motor : Load_motor;
        ref part torque_transducer : Torque_transducer;
        message step2 of Limit_torque_and_speed_independently_of_software_Start from guarding to safety_plc;
        message step3 of Apply_and_absorb_load_torque_Start from safety_plc to load_motor;
        message step4 of Measure_torque_high_range_Start from load_motor to torque_transducer;
        message step5 of Contain_a_failed_test_article_Start from torque_transducer to guarding;
    }
    occurrence def <'SC-06-SEQ'> Changeover_safe_standstill_swap_adapter_on_kinem_Sequence {
        doc /* Changeover: safe standstill, swap adapter on kinematic mount, load limits, alignment check: who does each step, in order */
        ref part guarding : Guarding;
        ref part adapter_plates : Adapter_plates;
        ref part bedplate : Bedplate;
        ref part safety_plc : Safety_PLC;
        ref part shaft : Shaft;
        message step2 of Hold_and_locate_the_DUT_Start from guarding to adapter_plates;
        message step3 of Accept_and_locate_modules_on_common_datums_Start from adapter_plates to bedplate;
        message step4 of Limit_torque_and_speed_independently_of_software_Start from bedplate to safety_plc;
        message step5 of Transmit_torque_between_load_and_DUT_Start from safety_plc to shaft;
    }
    occurrence def <'SC-07-SEQ'> Service_LOTO_replace_coupling_discs_re_align_re_Sequence {
        doc /* Service: LOTO, replace coupling discs, re-align, re-validate: who does each step, in order */
        ref part guarding : Guarding;
        ref part shaft : Shaft;
        ref part bedplate : Bedplate;
        message step2 of Transmit_torque_between_load_and_DUT_Start from guarding to shaft;
        message step3 of Isolate_vibration_and_carry_the_load_path_Start from shaft to bedplate;
    }
    occurrence def <'SC-08-SEQ'> Thermal_step_at_40_C_Sequence {
        doc /* Thermal step at 40 °C: who does each step, in order */
        ref part thermal_enclosure : Thermal_enclosure;
        ref part dut_supply : DUT_supply;
        ref part load_motor : Load_motor;
        ref part daq : DAQ;
        message step2 of Power_and_command_the_DUT_Start from thermal_enclosure to dut_supply;
        message step3 of Apply_and_absorb_load_torque_Start from dut_supply to load_motor;
        message step4 of Acquire_synchronised_data_Start from load_motor to daq;
    }
    occurrence def <'SC-09-SEQ'> Linear_actuator_fit_linear_module_push_pull_forc_Sequence {
        doc /* Linear actuator: fit linear module, push/pull force-speed sweep: who does each step, in order */
        ref part bedplate : Bedplate;
        ref part safety_plc : Safety_PLC;
        ref part linear_load_module : Linear_load_module;
        ref part dut_supply : DUT_supply;
        ref part daq : DAQ;
        message step2 of Limit_torque_and_speed_independently_of_software_Start from bedplate to safety_plc;
        message step3 of Apply_and_measure_linear_load_Start from safety_plc to linear_load_module;
        message step4 of Power_and_command_the_DUT_Start from linear_load_module to dut_supply;
        message step5 of Acquire_synchronised_data_Start from dut_supply to daq;
    }

    allocate Apply_and_absorb_load_torque to dynamometer_cell.load_motor;
    allocate Apply_and_absorb_load_torque to dynamometer_cell.load_drive;
    allocate Transmit_torque_between_load_and_DUT to dynamometer_cell.shaft;
    allocate Transmit_torque_between_load_and_DUT to dynamometer_cell.disc_couplings;
    allocate Transmit_torque_between_load_and_DUT to dynamometer_cell.pedestal;
    allocate Measure_torque_high_range to dynamometer_cell.torque_transducer;
    allocate Measure_low_torque_back_drive to dynamometer_cell.low_range_transducer;
    allocate Measure_speed_and_angle to dynamometer_cell.reference_encoder;
    allocate Hold_and_locate_the_DUT to dynamometer_cell.adapter_plates;
    allocate Hold_and_locate_the_DUT to dynamometer_cell.kinematic_mount;
    allocate Hold_and_locate_the_DUT to dynamometer_cell.bedplate;
    allocate React_locked_output_torque to dynamometer_cell.output_lock;
    allocate React_locked_output_torque to dynamometer_cell.bedplate;
    allocate Control_ambient_around_the_DUT to dynamometer_cell.thermal_enclosure;
    allocate Power_and_command_the_DUT to dynamometer_cell.dut_supply;
    allocate Power_and_command_the_DUT to dynamometer_cell.real_time_controller;
    allocate Acquire_synchronised_data to dynamometer_cell.daq;
    allocate Acquire_synchronised_data to dynamometer_cell.power_analyser;
    allocate Acquire_synchronised_data to dynamometer_cell.real_time_controller;
    allocate Sequence_tests_within_the_operating_envelope to dynamometer_cell.test_software;
    allocate Contain_a_failed_test_article to dynamometer_cell.guarding;
    allocate Keep_people_away_from_energised_motion to dynamometer_cell.guarding;
    allocate Keep_people_away_from_energised_motion to dynamometer_cell.safety_plc;
    allocate Limit_torque_and_speed_independently_of_software to dynamometer_cell.safety_plc;
    allocate Limit_torque_and_speed_independently_of_software to dynamometer_cell.slip_clutch;
    allocate Remove_heat_from_the_load_machine to dynamometer_cell.chiller;
    allocate Remove_heat_from_the_load_machine to dynamometer_cell.load_motor;
    allocate Apply_and_measure_linear_load to dynamometer_cell.linear_load_module;
    allocate Accept_and_locate_modules_on_common_datums to dynamometer_cell.bedplate;
    allocate Accept_and_locate_modules_on_common_datums to dynamometer_cell.kinematic_mount;
    allocate Accept_and_locate_modules_on_common_datums to dynamometer_cell.connector_panel;
    allocate Isolate_vibration_and_carry_the_load_path to dynamometer_cell.bedplate;
    allocate Isolate_vibration_and_carry_the_load_path to dynamometer_cell.isolation_mounts;

    item def DUT_limit_exceeded_temperature_current { doc /* DUT limit exceeded (temperature, current) */ }
    item def doors_closed_and_locked_operator_arms { doc /* doors closed and locked, operator arms */ }
    item def e_stop_over_speed_over_torque_or_door_lock_lost { doc /* e-stop, over-speed, over-torque or door lock lost */ }
    item def sequencer_start { doc /* sequencer start */ }
    item def standstill_confirmed_on_both_machines { doc /* standstill confirmed on both machines */ }
    state def DX_500_Modes {
        entry; then s_off;
        state <'S-OFF'> s_off { doc /* De-energised (LOTO possible) */ }
        state <'S-SAFE'> s_safe { doc /* Energised, safe standstill, doors unlockable */ }
        state <'S-ARMED'> s_armed { doc /* Doors locked, drives enabled */ }
        state <'S-RUN'> s_run { doc /* Test running */ }
        state <'S-STOP1'> s_stop1 { doc /* Category 1 stop */ }
        state <'S-FAULT'> s_fault { doc /* Fault */ }
        transition <'T-01'> t_01 first s_safe accept doors_closed_and_locked_operator_arms then s_armed; // guard: DUT type and limits loaded in safety PLC
        transition <'T-02'> t_02 first s_armed accept sequencer_start then s_run; // guard: alignment and calibration checks current
        transition <'T-03'> t_03 first s_run accept e_stop_over_speed_over_torque_or_door_lock_lost then s_stop1;
        transition <'T-04'> t_04 first s_stop1 accept standstill_confirmed_on_both_machines then s_safe;
        transition <'T-05'> t_05 first s_run accept DUT_limit_exceeded_temperature_current then s_fault;
    }
}
