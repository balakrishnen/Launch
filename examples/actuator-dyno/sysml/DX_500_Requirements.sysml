package DX_500_Requirements {
    private import ISQ::*;
    private import SI::*;
    private import DX_500_Structure::*;

    requirement <'N-01'> n_01 { doc /* Measure peak and continuous torque and speed of every rotary actuator type */ }
    requirement <'N-02'> n_02 { doc /* Measure back-drive torque below 1.5 Nm on the same cell that applies 375 Nm */ }
    requirement <'N-03'> n_03 { doc /* Measure efficiency maps and thermal behaviour at 40 °C */ }
    requirement <'N-04'> n_04 { doc /* Run torque-bandwidth chirps up to 200 Hz without the stand's own resonance in the data */ }
    requirement <'N-05'> n_05 { doc /* Run unattended durability for weeks with automatic limits */ }
    requirement <'N-06'> n_06 { doc /* Swap between actuator types quickly without losing alignment */ }
    requirement <'N-07'> n_07 { doc /* Apply impact torque and run to failure without hurting anyone or the load machine */ }
    requirement <'N-08'> n_08 { doc /* Nobody can reach rotating parts while energised */ }
    requirement <'N-09'> n_09 { doc /* Service bearings, couplings and sensors without re-aligning the whole line */ }
    requirement <'N-10'> n_10 { doc /* Every channel time-aligned and tagged with the unit, fixture and calibration */ }
    requirement <'N-11'> n_11 { doc /* A design we can copy for end-of-line test */ }
    requirement <'N-12'> n_12 { doc /* Test the linear ankle and wrist actuators without a second lab cell */ }

    requirement <'R-01'> r_01 {
        doc /* The cell shall apply and absorb up to 400 Nm continuous and 600 Nm for 100 ms at the DUT flange, in both directions. */
        subject cell : Dynamometer_cell;
        require constraint { cell.load_peak_nm >= 600 [N*m] }
        // derived from N-01, N-07
    }
    satisfy r_01 by dynamometer_cell;
    requirement <'R-02'> r_02 {
        doc /* The cell shall run the DUT flange from 0 to 40 rad/s (382 rpm) with speed ripple <= 0.5 %. */
        subject cell : Dynamometer_cell;
        require constraint { cell.speed_rad_s >= 40 [rad/s] }
        // derived from N-01
    }
    satisfy r_02 by dynamometer_cell;
    requirement <'R-03'> r_03 {
        doc /* Torque shall be measured within ±0.1 % of 500 Nm full scale (±0.5 Nm), traceable to ISO/IEC 17025. */
        subject cell : Dynamometer_cell;
        require constraint { cell.torque_err_nm <= 0.5 [N*m] }
        // derived from N-01
    }
    satisfy r_03 by dynamometer_cell;
    requirement <'R-04'> r_04 {
        doc /* Back-drive torque shall be measured from 0.05 to 5 Nm with resolution <= 0.01 Nm and noise <= 0.02 Nm rms. */
        subject cell : Dynamometer_cell;
        require constraint { cell.low_torque_noise_nm <= 0.02 [N*m] }
        // derived from N-02
    }
    satisfy r_04 by dynamometer_cell;
    requirement <'R-05'> r_05 {
        doc /* The first torsional mode of the shaft line shall be >= 400 Hz (2× the highest chirp frequency) with the heaviest DUT adapter. */
        subject cell : Dynamometer_cell;
        require constraint { cell.f_tors_hz >= 400 [Hz] }
        // derived from N-04
    }
    satisfy r_05 by dynamometer_cell;
    requirement <'R-06'> r_06 {
        doc /* Lateral critical speed of the shaft line shall be >= 3× the maximum test speed. */
        subject cell : Dynamometer_cell;
        require constraint { cell.crit_speed_ratio >= 3 }
        // derived from N-01
    }
    satisfy r_06 by dynamometer_cell;
    requirement <'R-07'> r_07 {
        doc /* Shaft-line alignment shall be within 0.05 mm parallel and 0.05 mrad angular, held after a changeover. */
        subject cell : Dynamometer_cell;
        require constraint { cell.misalign_mm <= 0.05 [mm] }
        // derived from N-06, N-09
    }
    satisfy r_07 by dynamometer_cell;
    requirement <'R-08'> r_08 {
        doc /* Efficiency shall be measured within ±0.5 points from electrical power (power analyser) and mechanical power (torque × speed), synchronised. */
        subject cell : Dynamometer_cell;
        require constraint { cell.eff_uncert_pts <= 0.5 }
        // derived from N-03, N-10
    }
    satisfy r_08 by dynamometer_cell;
    requirement <'R-09'> r_09 {
        doc /* The thermal enclosure shall hold the DUT ambient at 40 ± 1 °C in still air (< 0.2 m/s at the DUT). */
        subject cell : Dynamometer_cell;
        require constraint { cell.t_dev_c <= 1 [K] }
        // derived from N-03
    }
    satisfy r_09 by dynamometer_cell;
    requirement <'R-10'> r_10 {
        doc /* All channels (torque, speeds, currents, voltages, temperatures, DUT EtherCAT state) shall be sampled at >= 10 kHz on one clock, skew <= 10 µs. */
        subject cell : Dynamometer_cell;
        require constraint { cell.skew_us <= 10 [us] }
        // derived from N-10
    }
    satisfy r_10 by dynamometer_cell;
    requirement <'R-11'> r_11 {
        doc /* Changeover between RA-S, RA-M and RA-L shall take <= 15 min with alignment kept within R-07. */
        subject cell : Dynamometer_cell;
        require constraint { cell.changeover_min <= 15 [min] }
        // derived from N-06
    }
    satisfy r_11 by dynamometer_cell;
    requirement <'R-12'> r_12 {
        doc /* Guarding shall contain fragments from a failed DUT (gear or flange burst) at the maximum stored energy, per ISO 14120. */
        doc /* attribute: containment = pass */
        // derived from N-07, N-08
    }
    requirement <'R-13'> r_13 {
        doc /* Guard doors shall be interlocked with guard locking; opening is possible only at safe standstill of both machines; PL d. */
        doc /* attribute: interlock_pl = d */
        // derived from N-08
    }
    requirement <'R-14'> r_14 {
        doc /* Emergency stop shall bring both the load machine and the DUT to a stop (category 1) within 300 ms; STO on both drives. */
        subject cell : Dynamometer_cell;
        require constraint { cell.estop_ms <= 300 [ms] }
        // derived from N-08
    }
    satisfy r_14 by dynamometer_cell;
    requirement <'R-15'> r_15 {
        doc /* Torque and speed limits per DUT type shall be enforced in the safety PLC (safe speed and a shear-pin or slip clutch for torque), independent of the sequencer. */
        doc /* attribute: limit_trip = yes */
        // derived from N-07
    }
    requirement <'R-16'> r_16 {
        doc /* Lockout/tagout points shall isolate mains, the regenerative DC bus and DUT 48 V; stored energy discharged in <= 60 s. */
        subject cell : Dynamometer_cell;
        require constraint { cell.discharge_s <= 60 [s] }
        // derived from N-09
    }
    satisfy r_16 by dynamometer_cell;
    requirement <'R-17'> r_17 {
        doc /* Bearings, couplings and the transducer shall survive 2 years of 24/7 durability duty with reversing torque (fatigue safety factor >= 2 on shafts, Goodman). */
        subject cell : Dynamometer_cell;
        require constraint { cell.sf_fatigue >= 2 }
        // derived from N-05
    }
    satisfy r_17 by dynamometer_cell;
    requirement <'R-18'> r_18 {
        doc /* Scheduled availability shall be >= 90 % over a quarter of 24/7 operation. */
        subject cell : Dynamometer_cell;
        require constraint { cell.availability_pct >= 90 }
        // derived from N-05
    }
    satisfy r_18 by dynamometer_cell;
    requirement <'R-19'> r_19 {
        doc /* Gauge R&R for peak torque and back-drive torque shall be <= 10 % of tolerance. */
        subject cell : Dynamometer_cell;
        require constraint { cell.grr_pct <= 10 }
        // derived from N-01, N-11
    }
    satisfy r_19 by dynamometer_cell;
    requirement <'R-20'> r_20 {
        doc /* The DUT shall be powered from a bidirectional 48 V, 100 A supply and commanded over EtherCAT by the cell's real-time controller. */
        subject cell : Dynamometer_cell;
        require constraint { cell.dut_supply_a >= 100 [A] }
        // derived from N-01, N-05
    }
    satisfy r_20 by dynamometer_cell;
    requirement <'R-21'> r_21 {
        doc /* Regenerated load power shall return to the building DC bus; heat into the lab <= 3 kW at full continuous load. */
        subject cell : Dynamometer_cell;
        require constraint { cell.lab_heat_kw <= 3 [kW] }
        // derived from N-05
    }
    satisfy r_21 by dynamometer_cell;
    requirement <'R-23'> r_23 {
        doc /* A linear load module on the same bedplate and control system shall test LA-S and LA-L: up to 10 kN push/pull, 250 mm/s, force within ±0.1 % of 10 kN. */
        subject cell : Dynamometer_cell;
        require constraint { cell.lin_force_kn >= 10 [kN] }
        // derived from N-12
    }
    satisfy r_23 by dynamometer_cell;
    requirement <'R-24'> r_24 {
        doc /* Modules (load, measurement, DUT fixture, linear load, thermal) shall mount to common datums on the bedplate and share one connector panel and one safety zone, so a module can be added or swapped without re-validating the others. */
        doc /* attribute: module_interfaces = common */
        // derived from N-06, N-12
    }
    requirement <'R-22'> r_22 {
        doc /* The installed cost of one cell shall be <= $420k. */
        subject cell : Dynamometer_cell;
        require constraint { cell.cell_cost_usd <= 420000 }
        // derived from N-11
    }
    satisfy r_22 by dynamometer_cell;
}
