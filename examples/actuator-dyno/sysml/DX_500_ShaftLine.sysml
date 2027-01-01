package DX_500_ShaftLine {
    doc /* Hand-written model of the DX-500 shaft line: the first torsional mode of the stand is computed in SysML
         * from the stiffness and inertia values, and R-05 is checked live as the values change. */
    private import ISQ::*;
    private import SI::*;

    attribute def TorsionalStiffness;

    calc def TwoInertiaMode {
        doc /* First torsional mode of two inertias on a spring: f = sqrt(k (1/J1 + 1/J2)) / (2 pi) */
        in k;
        in J1 : MomentOfInertiaValue;
        in J2 : MomentOfInertiaValue;
        return f = sqrt(k * (1 / J1 + 1 / J2)) / (2 * pi);
    }

    part def ShaftLine {
        attribute J_load : MomentOfInertiaValue = 0.18 [kg*m^2] { doc /* load motor rotor, Q-J-LOAD */ }
        attribute J_dut : MomentOfInertiaValue = 0.109 [kg*m^2] { doc /* RA-L rotor reflected through 15:1, plus adapter */ }
        attribute k_coupling = 140000 [N*m/rad] { doc /* disc-pack coupling, catalog */ }
        attribute k_shaft = 600000 [N*m/rad];
        attribute k_flange = 800000 [N*m/rad];
        attribute k_series = 1 / (2 / k_coupling + 1 / k_shaft + 1 / k_flange);
        attribute f_tors : FrequencyValue = TwoInertiaMode(k_series, J_load, J_dut);
    }

    part shaftLine : ShaftLine;

    requirement standModeReq {  // refines R-05 with the stand's own numbers
        doc /* The shaft line's first torsional mode shall be at or above 400 Hz with the stiffest DUT. */
        subject s : ShaftLine;
        attribute fMin : FrequencyValue = 400 [Hz];
        require constraint { s.f_tors >= fMin }
    }
    satisfy standModeReq by shaftLine;
}
