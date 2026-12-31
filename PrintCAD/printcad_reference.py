"""Transient image and PDF underlays for the paint canvas."""
import os
from pathlib import Path
from printcad_design import Q,C,G,label,actions,STYLE

# The input path is data in the child environment, never shell code. Windows
# reports physical page dimensions in device-independent units (96 per inch).
_RENDER=r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$fileType=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$pdfType=[Windows.Data.Pdf.PdfDocument,Windows.Data.Pdf,ContentType=WindowsRuntime]
$ext=[System.WindowsRuntimeSystemExtensions]
$generic=$ext.GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Length -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1' } | Select-Object -First 1
function Wait-PrintCADResult($op,$type) {
    $task=$generic.MakeGenericMethod($type).Invoke($null,@($op))
    return $task.GetAwaiter().GetResult()
}
$file=Wait-PrintCADResult ($fileType::GetFileFromPathAsync($env:PRINTCAD_PDF)) $fileType
$doc=Wait-PrintCADResult ($pdfType::LoadFromFileAsync($file)) $pdfType
$page=$doc.GetPage([uint32]$env:PRINTCAD_INDEX)
$stream=New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
try {
    $options=New-Object Windows.Data.Pdf.PdfPageRenderOptions
    $ratio=2800/[Math]::Max($page.Size.Width,$page.Size.Height)
    $options.DestinationWidth=[uint32][Math]::Max(1.,[Math]::Round($ratio*$page.Size.Width))
    $options.DestinationHeight=[uint32][Math]::Max(1.,[Math]::Round($ratio*$page.Size.Height))
    $async=$ext.GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and !$_.IsGenericMethod -and $_.GetParameters().Length -eq 1 } | Select-Object -First 1
    $async.Invoke($null,@($page.RenderToStreamAsync($stream,$options))).GetAwaiter().GetResult() | Out-Null
    $stream.Seek(0)
    $reader=[System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream)
    $out=[Console]::OpenStandardOutput()
    $header=[Text.Encoding]::ASCII.GetBytes(("{0} {1}" -f $doc.PageCount,[int]($page.Size.Width*2540/96))+[char]10)
    $out.Write($header,0,$header.Length)
    $reader.CopyTo($out)
    $out.Flush()
} finally {
    $stream.Dispose()
    $page.Dispose()
}
"""

def command():
    return str(Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe")


class Settings(Q.QDialog):
    def __init__(self,aids,image=None,pdf=""):
        super().__init__(aids.ui)
        self.setWindowTitle("画像・PDF の下敷き")
        self.setStyleSheet(STYLE)
        self.setMinimumWidth(410)
        self.aids=aids
        self.pdf=pdf
        previous=aids.pdf_info if image is None and not pdf else None
        self.original=(aids.image,aids.picture_width,aids.picture_center,aids.opacity,
                       aids.ui.canvas.center,aids.ui.canvas.scale)
        self.source=image if image is not None else aids.image
        self.page_width=None
        self.busy=False
        self.stopping=False
        form=Q.QFormLayout(self)
        form.setContentsMargins(16,16,16,16)
        form.setFieldGrowthPolicy(Q.QFormLayout.AllNonFixedFieldsGrow)
        form.addRow(label("画像・PDF の下敷き","heading"))
        self.page=Q.QSpinBox()
        self.page.setKeyboardTracking(False)
        self.page.setRange(1,1)
        self.page.setAccessibleName("ページ")
        self.page.setEnabled(False)
        self.page.valueChanged.connect(self.render_page)
        if previous:
            self.pdf,index,count,self.page_width=previous
            self.page.blockSignals(True)
            self.page.setRange(1,count)
            self.page.setValue(index)
            self.page.setSuffix(f" / {count} ページ")
            self.page.setEnabled(count>1)
            self.page.blockSignals(False)
        if self.pdf:
            form.addRow("ページ",self.page)
        else:
            self.page.hide()
        self.sample=Q.QLabel()
        self.sample.setAlignment(C.Qt.AlignCenter)
        self.sample.setFixedHeight(155)
        self.sample.setStyleSheet("background:#e3edf1;border-radius:6px;")
        form.addRow(self.sample)
        self.fields=[]
        for key,value,lo,hi in (("幅",aids.picture_width,.01,10000),
                                ("中心 X",aids.picture_center.real,-10000,10000),
                                ("中心 Y",aids.picture_center.imag,-10000,10000),
                                ("不透明度",aids.opacity*100,5,100)):
            from printcad_design import ScrubSpin
            f=ScrubSpin()
            f.setDecimals(0 if key=="不透明度" else 2)
            f.setRange(lo,hi)
            f.setSuffix(" %" if key=="不透明度" else " mm")
            f.setValue(value)
            f.setAccessibleName(key)
            self.fields.append(f)
            form.addRow(key,f)
        self.slider=Q.QSlider(C.Qt.Horizontal)
        self.slider.setRange(5,100)
        self.slider.setValue(round(aids.opacity*100))
        self.slider.setAccessibleName("下敷きの濃さ")
        self.slider.valueChanged.connect(self.fields[-1].setValue)
        self.fields[-1].valueChanged.connect(lambda v:self.slider.setValue(round(v)))
        form.addRow("薄く　↔　濃く",self.slider)
        self.note=label("縦横比は固定です。下敷きは保存・印刷されません。")
        self.note.setWordWrap(True)
        form.addRow(self.note)
        buttons=Q.QDialogButtonBox(Q.QDialogButtonBox.Ok|Q.QDialogButtonBox.Cancel)
        actions(buttons,"下敷きにする")
        self.ok=buttons.button(Q.QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        for i,f in enumerate(self.fields):
            f.valueChanged.connect(lambda _,index=i:self.preview(index==0))
        self.process=C.QProcess(self)
        self.process.finished.connect(self.received)
        self.process.errorOccurred.connect(self.failed)
        self.timeout=C.QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.process.kill)
        if pdf:
            self.render_page()
        else:
            self.preview(image is not None)

    def render_page(self,*args):
        if self.busy or self.stopping:
            return
        self.busy=True
        self.page.setEnabled(False)
        self.ok.setEnabled(False)
        self.sample.setText("PDF を読み込んでいます…")
        self.note.setText("このPCで選択ページだけを画像に変換します。")
        env=C.QProcessEnvironment.systemEnvironment()
        env.insert("PRINTCAD_PDF",self.pdf)
        env.insert("PRINTCAD_INDEX",str(self.page.value()-1))
        self.process.setProcessEnvironment(env)
        self.timeout.start(30000)
        self.process.start(command(),["-NoLogo","-NoProfile","-NonInteractive","-Command",_RENDER])

    def failed(self,*args):
        self.timeout.stop()
        self.busy=False
        self.source=G.QImage()
        self.ok.setEnabled(False)
        self.page.setEnabled(self.page.maximum()>1)
        self.sample.setText("このページを表示できません")
        self.note.setText("PDFの保護設定・破損やWindows PowerShellの実行制限を確認してください。PNGやJPEGでも読み込めます。")

    def received(self,code,*args):
        self.timeout.stop()
        if self.stopping:
            return
        try:
            raw=bytes(self.process.readAllStandardOutput())
            self.process.readAllStandardError()
            header,png=raw.split(b"\n",1)
            count,width=map(int,header.split())
            image=G.QImage.fromData(png,"PNG")
            if code or count<1 or width<=0 or image.isNull():
                raise ValueError()
        except (ValueError,TypeError):
            self.failed()
            return
        self.page.setMaximum(count)
        self.page.setSuffix(f" / {count} ページ")
        self.page.setEnabled(count>1)
        self.source=image
        if self.page_width is None or self.fields[0].value()==self.page_width:
            self.fields[0].setValue(width/100)
        self.page_width=width/100
        self.busy=False
        self.note.setText(f"用紙幅 {width/100:g} mm。図面の縮尺と余白を確認してください。下敷きは保存・印刷されません。")
        self.preview(True)
        self.ok.setEnabled(True)

    def preview(self,fit):
        if self.busy or self.source.isNull():
            return
        a=self.aids
        a.image=self.source
        width,x,y,alpha=[f.value() for f in self.fields]
        a.picture_width=width
        a.picture_center=complex(x,y)
        a.opacity=alpha/100
        pix=G.QPixmap(360,150)
        pix.fill(G.QColor("#e3edf1"))
        painter=G.QPainter(pix)
        scaled=self.source.scaled(360,150,C.Qt.KeepAspectRatio,C.Qt.SmoothTransformation)
        painter.setOpacity(a.opacity)
        painter.drawImage((360-scaled.width())//2,(150-scaled.height())//2,scaled)
        painter.end()
        self.sample.setPixmap(pix)
        if fit:
            a.ui.canvas.fit()
        a.ui.canvas.update()

    def done(self,result):
        self.stopping=True
        self.timeout.stop()
        if self.process.state()!=C.QProcess.NotRunning:
            self.process.kill()
            self.process.waitForFinished(1500)
        a=self.aids
        if result and self.ok.isEnabled():
            a.pdf_info=(self.pdf,self.page.value(),self.page.maximum(),self.page_width) if self.pdf else None
            a.calibrate.show()
            a.adjust.show()
            a.clear.show()
        else:
            (a.image,a.picture_width,a.picture_center,a.opacity,a.ui.canvas.center,a.ui.canvas.scale)=self.original
            a.ui.canvas.update()
        super().done(result)
