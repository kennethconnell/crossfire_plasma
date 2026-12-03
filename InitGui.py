import os
import FreeCAD
import FreeCADGui as Gui


class CrossFirePlasmaWorkbench(Gui.Workbench):
    MenuText = "CrossFire Plasma"
    ToolTip = "2D Plasma CAM Workbench for Langmuir CrossFire (FireControl)"
    Icon = os.path.join(
        FreeCAD.getUserAppDataDir(), "Mod", "CrossFirePlasma", "plasma_icon.svg"
    )

    def Initialize(self):
        import PlasmaCommands
        self.list = [
            "Plasma_CreateCut",
            "Plasma_CutPreview",
            "Plasma_ExportTap",
        ]
        self.appendToolbar("CrossFire Plasma Tools", self.list)
        self.appendMenu("CrossFire Plasma", self.list)

    def Activated(self):
        pass

    def Deactivated(self):
        pass

    def ContextMenu(self, recipient):
        self.appendContextMenu("CrossFire Plasma", self.list)

    def GetClassName(self):
        return "Gui::PythonWorkbench"


Gui.addWorkbench(CrossFirePlasmaWorkbench())
