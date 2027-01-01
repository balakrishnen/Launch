package DX_500_Geometry {
    doc /* Envelopes of the main DX-500 parts, taken from the 3D model (approximate, mm). Frame: origin on the floor
         * at the centre of the bedplate, +X along the shaft line towards the DUT, +Z up. The shaft axis is at
         * y = -150, z = 630. Boxes sit on their frame origin (centre of the bottom face); cylinders start at their
         * frame origin and run along their local +Z, turned onto +X by a 90 degree rotation about Y. */
    private import ShapeItems::*;
    private import SpatialItems::*;
    private import MeasurementReferences::*;
    private import SI::mm;

    part cell : SpatialItem {
        part <'P-BASE'> bedplate :> subSpatialParts {
            item :>> shape : Box { :>> length = 2000 [mm]; :>> width = 800 [mm]; :>> height = 200 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((0, 0, 180)[source])); } }
        }
        part airMountA :> subSpatialParts {
            item :>> shape : Cylinder { :>> radius = 60 [mm]; :>> height = 180 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((-800, -300, 0)[source])); } }
        }
        part airMountB :> subSpatialParts {
            item :>> shape : Cylinder { :>> radius = 60 [mm]; :>> height = 180 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((800, -300, 0)[source])); } }
        }
        part airMountC :> subSpatialParts {
            item :>> shape : Cylinder { :>> radius = 60 [mm]; :>> height = 180 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((-800, 300, 0)[source])); } }
        }
        part airMountD :> subSpatialParts {
            item :>> shape : Cylinder { :>> radius = 60 [mm]; :>> height = 180 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((800, 300, 0)[source])); } }
        }
        part <'P-LOAD'> loadMotor :> subSpatialParts {
            item :>> shape : Cylinder { :>> radius = 220 [mm]; :>> height = 280 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((-930, -150, 630)[source]), new Rotation((0, 1, 0)[source], 90['°'])); } }
        }
        part <'P-CPL'> coupling1 :> subSpatialParts {
            item :>> shape : Cylinder { :>> radius = 75 [mm]; :>> height = 62 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((-600, -150, 630)[source]), new Rotation((0, 1, 0)[source], 90['°'])); } }
        }
        part <'P-PED'> pedestal :> subSpatialParts {
            item :>> shape : Box { :>> length = 150 [mm]; :>> width = 260 [mm]; :>> height = 310 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((-420, -150, 380)[source])); } }
        }
        part <'P-SHAFT'> shaft :> subSpatialParts {
            item :>> shape : Cylinder { :>> radius = 30 [mm]; :>> height = 316 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((-538, -150, 630)[source]), new Rotation((0, 1, 0)[source], 90['°'])); } }
        }
        part coupling2 :> subSpatialParts {
            item :>> shape : Cylinder { :>> radius = 75 [mm]; :>> height = 62 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((-250, -150, 630)[source]), new Rotation((0, 1, 0)[source], 90['°'])); } }
        }
        part <'P-TTX'> torqueFlange :> subSpatialParts {
            item :>> shape : Cylinder { :>> radius = 90 [mm]; :>> height = 40 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((-160, -150, 630)[source]), new Rotation((0, 1, 0)[source], 90['°'])); } }
        }
        part <'P-SLIP'> slipClutch :> subSpatialParts {
            item :>> shape : Cylinder { :>> radius = 65 [mm]; :>> height = 60 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((-110, -150, 630)[source]), new Rotation((0, 1, 0)[source], 90['°'])); } }
        }
        part <'P-DUT'> actuator :> subSpatialParts {
            item :>> shape : Cylinder { :>> radius = 70 [mm]; :>> height = 131 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((-50, -150, 630)[source]), new Rotation((0, 1, 0)[source], 90['°'])); } }
        }
        part <'P-ADPT'> adapterPlate :> subSpatialParts {
            item :>> shape : Cylinder { :>> radius = 125 [mm]; :>> height = 25 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((100, -150, 630)[source]), new Rotation((0, 1, 0)[source], 90['°'])); } }
        }
        part <'P-KIN'> fixture :> subSpatialParts {
            item :>> shape : Box { :>> length = 40 [mm]; :>> width = 400 [mm]; :>> height = 420 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((145, -150, 380)[source])); } }
        }
        part <'P-THERM'> thermalEnclosure :> subSpatialParts {
            item :>> shape : Box { :>> length = 460 [mm]; :>> width = 440 [mm]; :>> height = 520 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((130, -150, 380)[source])); } }
        }
        part <'P-LINMOD'> linearModule :> subSpatialParts {
            item :>> shape : Box { :>> length = 760 [mm]; :>> width = 160 [mm]; :>> height = 150 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((300, 230, 410)[source])); } }
        }
        part <'P-RTC'> controlRack :> subSpatialParts {
            item :>> shape : Box { :>> length = 600 [mm]; :>> width = 600 [mm]; :>> height = 1800 [mm]; }
            attribute :>> coordinateFrame { :>> transformation : TranslationRotationSequence { :>> elements = (new Translation((-1450, 0, 0)[source])); } }
        }
    }
}
