class PrintCADWorkbench(Workbench):
    MenuText = "PrintCAD"
    ToolTip = "3Dプリント用のかんたん設計"

    def Initialize(self):
        import printcad_ui
        self.ui = printcad_ui

    def Activated(self):
        self.ui.start()

    def Deactivated(self):
        self.ui.stop()

    def GetClassName(self):
        return "Gui::PythonWorkbench"

Gui.addWorkbench(PrintCADWorkbench())
