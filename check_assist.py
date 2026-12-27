from pathlib import Path
exec(Path("check_paint_extra.py").read_text("utf8").split("# Test the default view")[0])
import printcad_paint_assist as H
import traceback
# Match Editor.exec() in FreeCAD so viewport input filters do not capture simulated clicks.
ed.hide()
ed.setModal(True)
ed.show()
wait_ms(160)
try:
    face=M.rect(0j,20+10j)
    for name,i,area in [("オフセット",0,264),("オフセット",1,144),("オフセット",2,64),("オフセット",3,56),("角丸",0,196+math.pi),("面取り",0,198)]:
        shape=H.modify(face,name,1,i,None)
        print(name,shape.Area,flush=True)
        assert abs(shape.Area-area)<.001
    assert abs(H.modify(face,"面取り",1,0,0j).Area-199.5)<.001
    ed.select("輪郭")
    click(0j)
    def confirm():
        dialog=Q.QApplication.activeModalWidget()
        if dialog:
            QTest.keyClick(dialog,C.Qt.Key_Enter)
    cv.track(10+0j)
    C.QTimer.singleShot(150,confirm)
    QTest.keyClick(cv,C.Qt.Key_2)
    print(cv.vertices,flush=True)
    assert abs(cv.vertices[-1]-2)<.01
    click(2+5j)
    ed.inspect_btn.click()
    assert cv.proposed
    ed.repair_btn.click()
    assert abs(ed.current().shape.Area-5)<.01
    ed.restore(False)
    ed.select("輪郭")
    for z in (0j,10+10j,10j,10+0j):
        click(z)
    H.diagnose(ed)
    assert cv.issues[0][1]=="自己交差"
    cv.clear_path()
    ed.buttons["四角"].click()
    drag(-10-5j,10+5j)
    ed.select("範囲")
    click(0j)
    wait_ms(220)
    C.QTimer.singleShot(350,confirm)
    ed.adjustments[0].click()
    assert abs(ed.current().shape.Area-264)<.01
    ed.grab().save(str(folder/"assist.png"))
    ed.restore(False)
    assert abs(ed.current().shape.Area-200)<.01
    ed.restore(False)
    ed.buttons["四角"].click()
    ed.numeric.setChecked(True)
    wait_ms(180)
    def dims():
        dlg=Q.QApplication.activeModalWidget()
        fields=dlg.findChildren(Q.QLineEdit)
        fields[0].setText("50")
        QTest.keyClick(fields[0],C.Qt.Key_Tab)
        fields[1].setText("30")
        confirm()
    QTest.mouseMove(cv,pt(0j))
    wait_ms(100)
    C.QTimer.singleShot(200,dims)
    click(0j)
    assert ed.current().shape is not None, (ed.status.text(),cv.start,ed.tool,ed.numeric.isChecked())
    assert abs(ed.current().shape.Area-1500)<.01
    ed.select("円")
    def diameter():
        dlg=Q.QApplication.activeModalWidget()
        dlg.findChild(Q.QLineEdit).setText("20")
        confirm()
    C.QTimer.singleShot(200,diameter)
    click(-20+0j)
    assert abs(ed.current().items()[-1][0].Area-100*math.pi)<.01
    ed.select("輪郭")
    cv.vertices=[0j,10+0j,5+0j,5+5j]
    cv.bends=[None]*3
    assert any(name=="辺の重複" for _,name in H.inspect_path(cv))
    cv.vertices=[0j,5+0j]
    cv.bends=[None]
    assert H.infer(ux,10+0j,10+0j,True)==10+0j and ux.note=="等間隔"
    cv.clear_path()
    cv.vertices=[0j]
    ux.lines=[(0j,10+0j)]
    ux.centers=[]
    ux.circles=[]
    for pos,match in [(5+0j,"平行"),(5j,"直角"),(6+8j,"同じ長さ")]:
        H.infer(ux,pos,pos,True)
        assert match in ux.note,(match,ux.note)
    cv.vertices=[]
    H.infer(ux,12+0j,12+0j,True)
    assert ux.note=="延長線"
    H.references(ux,M.circle(0j,5+0j))
    cv.vertices=[5+10j]
    H.infer(ux,5+0j,5+0j,True)
    assert ux.note=="接点",ux.note
    cv.clear_path()
    ed.select("直線")
    ed.numeric.setChecked(True)
    wait_ms(180)
    def wall():
        dlg=Q.QApplication.activeModalWidget()
        fields=dlg.findChildren(Q.QLineEdit)
        fields[0].setText("30")
        fields[1].setText("45")
        confirm()
    C.QTimer.singleShot(150,wall)
    click(-20-20j)
    assert abs(ux.latest.b-ux.latest.a-30*(1+1j)/math.sqrt(2))<.001
    import cmath,time
    cv.vertices=[50*cmath.exp(2j*math.pi*i/200) for i in range(200)]
    cv.bends=[None]*199
    start=time.perf_counter()
    assert not H.inspect_path(cv)
    print("200 edges diagnostic ms",round((time.perf_counter()-start)*1000,2),flush=True)
    print("ASSIST PASS",flush=True)
except BaseException:
    traceback.print_exc()
    os._exit(1)
os._exit(0)
