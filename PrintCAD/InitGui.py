class PrintCADWorkbench(Workbench):
    import os as _os
    import FreeCAD as _app
    Icon = _os.path.join(_app.getUserAppDataDir(),"Mod","PrintCAD","PrintCAD.svg")
    MenuText = "PrintCAD"
    ToolTip = "3Dプリント用のかんたん設計"

    def Initialize(self):
        import printcad_ui
        self.ui = printcad_ui
        self.ui.register_context()

    def ContextMenu(self,recipient):
        panel=self.ui.panel
        if panel and recipient in ("View","Tree"):
            panel.refresh()
            keys=[self.ui.context_ids[k] for k in panel.context_ops+["プロパティ"]]
            self.appendContextMenu("PrintCAD",keys)

    def Activated(self):
        self.ui.start()

    def Deactivated(self):
        self.ui.stop()

    def GetClassName(self):
        return "Gui::PythonWorkbench"

Gui.addWorkbench(PrintCADWorkbench())
