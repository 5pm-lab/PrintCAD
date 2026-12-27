# PrintCAD · Quick start

PrintCAD is a Japanese-language workbench for Windows FreeCAD 1.0.2 and 1.1.0. Measurements use millimetres. This guide pairs English instructions with the Japanese controls.

1. Save your work. Extract the full MIT release ZIP and keep the PrintCAD folder next to Install-PrintCAD.FCMacro.
2. Open the desired FreeCAD version. Run Install-PrintCAD.FCMacro from Macro → Macros, verify the destination and restart. Select PrintCAD in the workbench menu.
3. Under 便利 (Utilities), open ベッド寸法 (Bed size) to set width and depth. The coloured grid is a reference. Check the height and final placement in your slicer.
4. Choose はじめての使い方 (Getting started) and 新しい文書で 5 ステップ練習 (Guided practice). Follow the highlighted action in the panel. Select the top face for the hole and a vertical edge for the fillet.
5. Save the editable document as FCStd. Use 印刷 → STL出力 (Print → Export STL) to export a selected solid.

## Paint Sketch

Choose 作成 → ペイントスケッチ (Create → Paint Sketch). Choose 輪郭 (Profile) and click corners. Press A to switch the next segment to 円弧 (Arc). Click the endpoint, then a point on the curve. Click the start again to close. Select 範囲 (Select) and click a figure to move, round or offset it. Drag across the canvas to select a rectangular area. Press Esc to deselect.

下書きを復元 (Restore draft) in 便利 restores a local snapshot as a separate object. The default interval is 30 seconds. Closing or cancelling the editor also saves eligible changes when enabled. Only the eight most recent sessions are kept. Reference images and undo history are excluded. Save your FCStd document independently.

For removal, close FreeCAD and move the PrintCAD folder out of the active profile's Mod directory. To roll back, copy the installer backup back to Mod/PrintCAD. Keep your documents.
